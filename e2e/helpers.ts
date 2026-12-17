import { expect, type APIRequestContext, type Page } from '@playwright/test';

export type AuditLine = {
  event: string;
  lead_id: string;
  status: string;
  disposition?: string;
  pipeline_step: string;
  dial_lists: string[];
  contact_name?: string;
};

export async function openAppShell(page: Page): Promise<void> {
  await page.goto('/');
  await expect(page.locator('.app-shell')).toBeVisible({ timeout: 30_000 });
  await expect(page.locator('#loginGate')).toBeHidden();
}

export async function goToPipelineTab(page: Page): Promise<void> {
  await page.locator('#pipelineTabButton').click();
  await expect(page.locator('#pipelineTabPanel')).toBeVisible();
  await expect(page.locator('#pipelineBoard')).toBeVisible();
}

export async function goToProspectsTab(page: Page): Promise<void> {
  await page.locator('#prospectsTabButton').click();
  await expect(page.locator('#prospectsTabPanel')).toBeVisible();
  await expect(page.locator('#crmTable')).toBeVisible({ timeout: 15_000 });
}

export async function importCsv(
  request: APIRequestContext,
  csvBody: string,
): Promise<{ import: Record<string, unknown>; state?: Record<string, unknown> }> {
  const response = await request.post('/api/import', {
    data: csvBody,
    headers: { 'Content-Type': 'text/csv' },
  });
  expect(response.ok(), `CSV import failed ${response.status()}: ${await response.text()}`).toBeTruthy();
  return (await response.json()) as { import: Record<string, unknown>; state?: Record<string, unknown> };
}

export type LeadCatalogRow = {
  id: string;
  contact_name?: string;
  city?: string;
  category?: string;
  import_fields?: Record<string, string>;
};

export async function findLeadInCatalog(
  request: APIRequestContext,
  match: (lead: LeadCatalogRow) => boolean,
): Promise<{ lead: LeadCatalogRow; import_columns: { key: string; label: string }[] }> {
  for (let offset = 0; offset < 2000; offset += 50) {
    const response = await request.get(`/api/leads?offset=${offset}&limit=50`);
    expect(response.ok()).toBeTruthy();
    const catalog = (await response.json()) as {
      leads?: LeadCatalogRow[];
      import_columns?: { key: string; label: string }[];
      leads_pagination?: { has_more?: boolean };
    };
    const lead = catalog.leads?.find(match);
    if (lead?.id) {
      return { lead, import_columns: catalog.import_columns || [] };
    }
    if (!catalog.leads_pagination?.has_more) break;
  }
  throw new Error('Lead not found in CRM catalog');
}

/** Reload so poller picks up API-side lead mutations before pipeline assertions. */
export async function reloadApp(page: Page): Promise<void> {
  await page.goto('/');
  await expect(page.locator('#loginGate')).toBeHidden({ timeout: 30_000 });
  await expect(page.locator('.app-shell')).toBeVisible({ timeout: 30_000 });
}

export function futureIso(hoursAhead = 24): string {
  return new Date(Date.now() + hoursAhead * 3_600_000).toISOString();
}

export function uniquePhone(): string {
  const tail = `${Date.now()}${Math.floor(Math.random() * 1e6)}`.replace(/\D/g, '').slice(-7);
  return `+1202${tail.padStart(7, '0').slice(0, 7)}`;
}

export async function createLead(
  request: APIRequestContext,
  label: string,
): Promise<{ id: string; contact_name: string }> {
  const contact_name = label;
  const response = await request.post('/api/leads', {
    data: {
      contact_name,
      company: `E2E ${label}`,
      phone: uniquePhone(),
      timezone: 'Eastern',
    },
  });
  if (!response.ok()) {
    const text = await response.text();
    throw new Error(`createLead failed ${response.status()}: ${text}`);
  }
  const body = await response.json();
  const lead = body.lead as { id: string; contact_name: string };
  expect(lead.id).toBeTruthy();
  return { id: lead.id, contact_name: lead.contact_name || contact_name };
}

export async function postDisposition(
  request: APIRequestContext,
  leadId: string,
  disposition: string,
  scheduled_until?: string,
): Promise<void> {
  const normalized = disposition === 'follow_up' ? 'callback' : disposition;
  const data: Record<string, string> = { disposition: normalized };
  const needsSchedule = ['callback', 'site_walk_booked', 'booked'].includes(normalized);
  if (scheduled_until) {
    data.scheduled_until = scheduled_until;
  } else if (needsSchedule) {
    data.scheduled_until = futureIso(normalized === 'callback' ? 4 : 24);
  }
  const response = await request.post(`/api/leads/${encodeURIComponent(leadId)}/status`, {
    data,
  });
  expect(response.ok(), `disposition ${disposition} failed: ${response.status()}`).toBeTruthy();
}

export async function postCrmStatus(
  request: APIRequestContext,
  leadId: string,
  status: string,
): Promise<void> {
  const response = await request.post(`/api/leads/${encodeURIComponent(leadId)}/status`, {
    data: { status, crm_only: true },
  });
  expect(response.ok(), `crm status ${status} failed: ${response.status()}`).toBeTruthy();
}

/** Pin a prospect at the front of the dial pool (queue anchor) for disposition UI tests. */
export async function pinQueueProspect(request: APIRequestContext, leadId: string): Promise<void> {
  await postCrmStatus(request, leadId, 'new');
}

export async function waitForNextLeadId(
  request: APIRequestContext,
  leadId: string,
  timeoutMs = 10_000,
): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const response = await request.get('/api/live');
    if (response.ok()) {
      const payload = (await response.json()) as { next_lead?: { id?: string } };
      if (payload.next_lead?.id === leadId) {
        return;
      }
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error(`Timed out waiting for next_lead ${leadId}`);
}

export async function fetchAuditForLead(
  request: APIRequestContext,
  leadId: string,
): Promise<AuditLine[]> {
  const response = await request.get('/api/e2e/audit-log');
  expect(response.ok()).toBeTruthy();
  const body = await response.json() as { enabled: boolean; lines: AuditLine[] };
  expect(body.enabled, 'E2E audit log not enabled — use local e2e_server (not existing Supabase server)').toBe(true);
  return body.lines.filter((line) => line.lead_id === leadId && line.event === 'prospect_routed');
}

export async function expectPipelineCard(
  page: Page,
  contactName: string,
  columnKey: string,
  options: { archive?: boolean } = {},
): Promise<void> {
  if (options.archive) {
    const panel = page.locator('#pipelineArchivePanel');
    await panel.evaluate((el) => {
      (el as HTMLDetailsElement).open = true;
    });
    const board = page.locator('#pipelineArchiveBoard');
    await expect(board).toBeVisible();
    const column = board.locator(`.pipeline-column[data-pipeline-step="${columnKey}"]`);
    await expect(column.getByRole('listitem').filter({ hasText: contactName })).toBeVisible({
      timeout: 15_000,
    });
    return;
  }
  const column = page.locator(`#pipelineBoard .pipeline-column[data-pipeline-step="${columnKey}"]`);
  await expect(column).toBeVisible();
  await expect(column.getByRole('listitem').filter({ hasText: contactName })).toBeVisible({
    timeout: 15_000,
  });
}

export async function refreshLeadsOnClient(page: Page): Promise<void> {
  await page.evaluate(() => {
    const nav = document.getElementById('pipelineTabButton');
    nav?.click();
  });
  await page.waitForTimeout(500);
}