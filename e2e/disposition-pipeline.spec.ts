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
    column: 'new',
    label: 'E2E Disposition No Answer',
    expectStatus: 'dialed',
    archive: false,
  },
  {
    disposition: 'callback',
    column: 'new',
    label: 'E2E Disposition Callback',
    expectStatus: 'dialed',
    archive: false,
    needsSchedule: true,
  },
  {
    disposition: 'site_walk_booked',
    column: 'walk_booked',
    label: 'E2E Disposition Site Walk',
    expectStatus: 'moved_up',
    archive: false,
    needsSchedule: true,
  },
  {
    disposition: 'disqualified',
    column: 'lost_not_a_fit',
    label: 'E2E Disposition Disqualified',
    expectStatus: 'disqualified',
    archive: false,
  },
  {
    disposition: 'wrong_number',
    column: 'lost_not_a_fit',
    label: 'E2E Disposition Wrong Number',
    expectStatus: 'disqualified',
    archive: true,
  },
] as const;

const CRM_STATUS_CASES = [
  { status: 'new', column: 'new', label: 'E2E CRM New', archive: false, expectDialLists: ['new'] },
  {
    status: 'moved_up',
    column: 'right_person',
    label: 'E2E CRM Moved Up',
    archive: false,
    expectDialLists: [],
  },
  {
    status: 'dialed',
    column: 'new',
    label: 'E2E CRM Dialed',
    archive: false,
    expectDialLists: [],
  },
  {
    status: 'disqualified',
    column: 'lost_not_a_fit',
    label: 'E2E CRM Disqualified',
    archive: false,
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
      }
      expect(last.dial_lists).toEqual([]);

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
      expect(last.pipeline_step).toBe(item.column);
      if (item.expectDialLists.length) {
        expect(last.dial_lists).toEqual(item.expectDialLists);
      }

      await reloadApp(page);
      await goToPipelineTab(page);
      await expectPipelineCard(page, lead.contact_name, item.column, { archive: false });
    });
  }
});

test.describe('Dialer disposition buttons', () => {
  test('click Moved up on queue prospect updates audit + pipeline', async ({ page, request }) => {
    const tag = `UiMovedUp${Date.now()}`;
    const lead = await createLead(request, `${tag} Caller`);
    await pinQueueProspect(request, lead.id);
    await waitForNextLeadId(request, lead.id);
    await reloadApp(page);

    await page.locator('#dialerTabButton').click();
    const target = page.locator('#crmStatusTarget');
    await expect(target).toBeVisible({ timeout: 15_000 });
    await expect(target).toContainText(tag, { timeout: 15_000 });

    const movedUp = page.locator('#crmStatusButtons').getByRole('button', {
      name: 'Moved up (qualified)',
      exact: true,
    });
    await expect(movedUp).toBeEnabled();
    await movedUp.click();
    await page.waitForResponse((res) => res.url().includes('/status') && res.ok());

    const audit = await fetchAuditForLead(request, lead.id);
    expect(audit.some((line) => line.disposition === 'moved_up' || line.status === 'moved_up')).toBe(true);

    await reloadApp(page);
    await goToPipelineTab(page);
    await expectPipelineCard(page, lead.contact_name, 'right_person');
  });
});