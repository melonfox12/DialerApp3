import { test, expect } from '@playwright/test';
import { createLead, openAppShell, postDisposition } from './helpers';

const CSV_HEADER =
  'date,dials,conversations_30s,followups_added,walkthroughs_booked';

function easternTodayIso(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(new Date());
}

function parseCsv(text: string): string[][] {
  return text
    .trim()
    .split(/\r?\n/)
    .map((line) => line.split(','));
}

test.describe('Daily activity export', () => {
  test('GET /api/activity/daily omits all-zero days in range export', async ({ request }) => {
    const response = await request.get('/api/activity/daily?from=2026-03-01&to=2026-03-03&scope=me');
    expect(response.ok()).toBeTruthy();
    expect(response.headers()['content-type']).toContain('text/csv');
    expect(response.headers()['content-disposition']).toContain('godial-activity-2026-03-01_to_2026-03-03.csv');

    const text = await response.text();
    const rows = parseCsv(text);
    expect(rows[0].join(',')).toBe(CSV_HEADER);
    expect(rows).toHaveLength(1);
  });

  test('no_answer disposition does not add followups_added', async ({ request }) => {
    const day = easternTodayIso();
    const { id } = await createLead(request, 'E2E Activity No Answer');
    await postDisposition(request, id, 'no_answer');

    const response = await request.get(
      `/api/activity/daily?from=${day}&to=${day}&scope=me`,
    );
    expect(response.ok()).toBeTruthy();
    const rows = parseCsv(await response.text());
    if (rows.length > 1) {
      expect(Number(rows[1][3])).toBe(0);
    }
  });

  test('scope=team is refused without manager membership', async ({ request }) => {
    const day = easternTodayIso();
    const response = await request.get(
      `/api/activity/daily?from=${day}&to=${day}&scope=team`,
    );
    expect(response.ok()).toBeFalsy();
    const body = await response.text();
    expect(body).toMatch(/manager|team/i);
  });

  test('session summary downloads today activity CSV', async ({ page }) => {
    await openAppShell(page);
    await page.evaluate(() => {
      const dialog = document.getElementById('sessionSummaryDialog') as HTMLDialogElement;
      dialog?.showModal();
    });
    const exportButton = page.getByRole('button', { name: "Export today's activity" });
    await expect(exportButton).toBeVisible();

    const [download] = await Promise.all([
      page.waitForEvent('download'),
      exportButton.click(),
    ]);
    const name = download.suggestedFilename();
    expect(name).toMatch(/^godial-activity-\d{4}-\d{2}-\d{2}\.csv$/);

    const path = await download.path();
    expect(path).toBeTruthy();
    const fs = await import('node:fs/promises');
    const text = await fs.readFile(path!, 'utf-8');
    expect(text.split(/\r?\n/)[0]).toBe(CSV_HEADER);
  });

  test('performance panel exports activity CSV for selected range', async ({ page }) => {
    await openAppShell(page);
    const day = easternTodayIso();
    await page.evaluate(({ dayIso }) => {
      const metrics = document.getElementById('metricsPanel');
      const panel = document.getElementById('performanceTabPanel');
      if (metrics) metrics.hidden = false;
      if (panel) panel.hidden = false;
      const from = document.querySelector(
        '#performanceActivityExport [data-activity-from]',
      ) as HTMLInputElement;
      const to = document.querySelector(
        '#performanceActivityExport [data-activity-to]',
      ) as HTMLInputElement;
      if (from) from.value = dayIso;
      if (to) to.value = dayIso;
    }, { dayIso: day });

    const exportButton = page.locator('#performanceActivityExport [data-activity-export]');
    await expect(exportButton).toBeVisible();

    const [download] = await Promise.all([
      page.waitForEvent('download'),
      exportButton.click(),
    ]);
    expect(download.suggestedFilename()).toBe(`godial-activity-${day}.csv`);
  });
});