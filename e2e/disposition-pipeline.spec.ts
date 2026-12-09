import { test, expect } from '@playwright/test';
import {
  createLead,
  expectPipelineCard,
  fetchAuditForLead,
  futureIso,
  goToPipelineTab,
  openAppShell,
  postCrmStatus,
  pinQueueProspect,
  postDisposition,
  reloadApp,
  waitForNextLeadId,
} from './helpers';

const DISPOSITION_CASES = [
  {
    disposition: 'no_answer',
    column: 'lead',
    label: 'E2E Disposition No Answer',
    expectStatus: 'dialed',
    archive: false,
  },
  {
    disposition: 'callback',
    column: 'lead',
    label: 'E2E Disposition Callback',
    expectStatus: 'dialed',
    archive: false,
    needsSchedule: true,
  },
  {
    disposition: 'site_walk_booked',
    column: 'site_walk_booked',
    label: 'E2E Disposition Site Walk',
    expectStatus: 'booked',
    archive: false,
    needsSchedule: true,
  },
  {
    disposition: 'disqualified',
    column: 'disqualified',
    label: 'E2E Disposition Disqualified',
    expectStatus: 'closed',
    archive: true,
  },
  {
    disposition: 'wrong_number',
    column: 'wrong_number',
    label: 'E2E Disposition Wrong Number',
    expectStatus: 'closed',
    archive: true,
  },
] as const;

const CRM_STATUS_CASES = [
  { status: 'new', column: 'lead', label: 'E2E CRM New', archive: false, expectDialLists: ['new'] },
  {
    status: 'contact_engaged',
    column: 'lead',
    label: 'E2E CRM Engaged',
    archive: false,
    expectDialLists: [],
  },
  {
    status: 'dialed',
    column: 'lead',
    label: 'E2E CRM No Answer',
    archive: false,
    expectDialLists: [],
  },
  {
    status: 'booked',
    column: 'site_walk_booked',
    label: 'E2E CRM Booked',
    archive: false,
    expectDialLists: [],
  },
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
      const schedule = item.needsSchedule ? futureIso(item.disposition === 'callback' ? 4 : 24) : undefined;
      await postDisposition(request, lead.id, item.disposition, schedule);

      const audit = await fetchAuditForLead(request, lead.id);
      expect(audit.length, 'audit log should record routing').toBeGreaterThan(0);
      const last = audit[audit.length - 1];
      expect(last.status).toBe(item.expectStatus);
      if (!item.archive) {
        expect(last.pipeline_step).toBe(item.column);
      } else {
        expect(last.pipeline_step).toBe('lead');
        expect(last.dial_lists).toEqual([]);
      }

      if (item.archive) {
        const listed = await request.get('/api/leads?archive=all&limit=200');
        expect(listed.ok()).toBeTruthy();
        const body = (await listed.json()) as { leads: { id: string; archived_at?: string }[] };
        const row = body.leads.find((row) => row.id === lead.id);
        expect(row?.archived_at).toBeTruthy();
      } else {
        await reloadApp(page);
        await goToPipelineTab(page);
        await expectPipelineCard(page, lead.contact_name, item.column, { archive: false });
      }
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

      if (item.archive) {
        await reloadApp(page);
        await goToPipelineTab(page);
        await expectPipelineCard(page, lead.contact_name, item.column, { archive: true });
      } else {
        await reloadApp(page);
        await goToPipelineTab(page);
        await expectPipelineCard(page, lead.contact_name, item.column, { archive: false });
      }
    });
  }
});

test.describe('Dialer disposition buttons', () => {
  test('click No answer on queue prospect updates audit + pipeline', async ({ page, request }) => {
    const tag = `UiNoAnswer${Date.now()}`;
    const lead = await createLead(request, `${tag} Caller`);
    await pinQueueProspect(request, lead.id);
    await waitForNextLeadId(request, lead.id);
    await reloadApp(page);

    await page.locator('#dialerTabButton').click();
    const target = page.locator('#crmStatusTarget');
    await expect(target).toBeVisible({ timeout: 15_000 });
    await expect(target).toContainText(tag, { timeout: 15_000 });

    const noAnswer = page.locator('#crmStatusButtons').getByRole('button', { name: 'No answer', exact: true });
    await expect(noAnswer).toBeEnabled();
    await noAnswer.click();
    await page.waitForResponse((res) => res.url().includes('/status') && res.ok());

    const audit = await fetchAuditForLead(request, lead.id);
    expect(audit.some((line) => line.disposition === 'no_answer')).toBe(true);

    await reloadApp(page);
    await goToPipelineTab(page);
    await expectPipelineCard(page, lead.contact_name, 'lead');
  });
});