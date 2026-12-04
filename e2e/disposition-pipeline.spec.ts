import { test, expect } from '@playwright/test';
import {
  createLead,
  expectPipelineCard,
  fetchAuditForLead,
  goToPipelineTab,
  openAppShell,
  postCrmStatus,
  postDisposition,
  reloadApp,
} from './helpers';

const DISPOSITION_CASES = [
  {
    disposition: 'follow_up',
    column: 'follow_up',
    label: 'E2E Disposition Follow Up',
    expectDialLists: [] as string[],
    archive: false,
  },
  {
    disposition: 'no_answer',
    column: 'no_answer',
    label: 'E2E Disposition No Answer',
    expectDialLists: [] as string[],
    archive: false,
  },
  {
    disposition: 'booked',
    column: 'booked',
    label: 'E2E Disposition Booked',
    expectDialLists: [] as string[],
    archive: false,
  },
  {
    disposition: 'disqualified',
    column: 'disqualified',
    label: 'E2E Disposition Disqualified',
    expectDialLists: [] as string[],
    archive: true,
  },
  {
    disposition: 'wrong_number',
    column: 'wrong_number',
    label: 'E2E Disposition Wrong Number',
    expectDialLists: [] as string[],
    archive: true,
  },
] as const;

const CRM_STATUS_CASES = [
  { status: 'new', column: 'new', label: 'E2E CRM New', archive: false, expectDialLists: ['new'] },
  {
    status: 'contact_engaged',
    column: 'follow_up',
    label: 'E2E CRM Follow Up',
    archive: false,
    expectDialLists: [],
  },
  {
    status: 'dialed',
    column: 'no_answer',
    label: 'E2E CRM No Answer',
    archive: false,
    expectDialLists: [],
  },
  { status: 'booked', column: 'booked', label: 'E2E CRM Booked', archive: false, expectDialLists: [] },
  {
    status: 'closed',
    column: 'disqualified',
    label: 'E2E CRM Disqualified',
    archive: true,
    expectDialLists: [],
  },
] as const;

test.describe('Disposition routing audit + pipeline columns', () => {
  test.beforeEach(async ({ page }) => {
    await openAppShell(page);
  });

  for (const item of DISPOSITION_CASES) {
    test(`disposition ${item.disposition} → pipeline ${item.column}`, async ({ page, request }) => {
      const lead = await createLead(request, item.label);
      await postDisposition(request, lead.id, item.disposition);

      const audit = await fetchAuditForLead(request, lead.id);
      expect(audit.length, 'audit log should record routing').toBeGreaterThan(0);
      const last = audit[audit.length - 1];
      if (!item.archive) {
        expect(last.pipeline_step).toBe(item.column);
      }
      if (item.disposition === 'no_answer') {
        expect(last.status).toBe('dialed');
        expect(last.disposition).toBe('no_answer');
        expect(last.dial_lists).toEqual([]);
      }
      if (item.disposition === 'follow_up') {
        expect(last.status).toBe('contact_engaged');
        expect(last.pipeline_step).toBe('follow_up');
      }
      if (item.disposition === 'booked') {
        expect(last.status).toBe('booked');
        expect(last.pipeline_step).toBe('booked');
      }
      if (item.disposition === 'disqualified' || item.disposition === 'wrong_number') {
        expect(last.status).toBe('closed');
        expect(last.dial_lists).toEqual([]);
      }

      await reloadApp(page);
      await goToPipelineTab(page);
      await expectPipelineCard(page, lead.contact_name, item.column, { archive: item.archive });
    });
  }

  for (const item of CRM_STATUS_CASES) {
    test(`CRM status ${item.status} → pipeline ${item.column}`, async ({ page, request }) => {
      const lead = await createLead(request, item.label);
      await postCrmStatus(request, lead.id, item.status);

      const audit = await fetchAuditForLead(request, lead.id);
      expect(audit.length).toBeGreaterThan(0);
      const last = audit[audit.length - 1];
      expect(last.status).toBe(item.status);
      if (item.status !== 'closed') {
        expect(last.pipeline_step).toBe(item.column);
      }
      if (item.expectDialLists.length) {
        expect(last.dial_lists).toEqual(item.expectDialLists);
      }

      await reloadApp(page);
      await goToPipelineTab(page);
      await expectPipelineCard(page, lead.contact_name, item.column, { archive: item.archive });
    });
  }
});

test.describe('Dialer disposition buttons', () => {
  test('click No answer on queue prospect updates audit + pipeline', async ({ page, request }) => {
    const lead = await createLead(request, 'E2E UI No Answer Sole');
    await reloadApp(page);

    await page.locator('#dialerTabButton').click();
    const target = page.locator('#crmStatusTarget');
    await expect(target).toBeVisible({ timeout: 15_000 });
    const queueLabel = (await target.textContent())?.trim() || '';
    if (!queueLabel.includes(lead.contact_name)) {
      test.skip(true, `Queue shows "${queueLabel}" — need isolated next prospect for UI disposition`);
    }

    const noAnswer = page.locator('#crmStatusButtons').getByRole('button', { name: 'No answer', exact: true });
    await expect(noAnswer).toBeEnabled();
    await noAnswer.click();
    await page.waitForResponse((res) => res.url().includes('/status') && res.ok());

    const audit = await fetchAuditForLead(request, lead.id);
    expect(audit.some((line) => line.disposition === 'no_answer')).toBe(true);

    await reloadApp(page);
    await goToPipelineTab(page);
    await expectPipelineCard(page, lead.contact_name, 'no_answer');
  });
});