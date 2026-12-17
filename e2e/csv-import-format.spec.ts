import { expect, test } from '@playwright/test';
import {
  findLeadInCatalog,
  goToProspectsTab,
  importCsv,
  openAppShell,
  reloadApp,
  uniquePhone,
} from './helpers';

test.describe('CSV import (format guide)', () => {
  test('maps core columns and shows extra columns in Prospects', async ({ page, request }) => {
    const phone = uniquePhone();
    const contact = `Guide Import ${Date.now()}`;
    const referral = `Partner-${Date.now().toString(36)}`;
    const csv = [
      'Company,Contact name,Decision maker,Phone,City,State,Lead tier,Lead score,Signal,Category,Timezone,Call status,Pipeline status,Referral source,Lot size acres',
      `E2E Guide Co,${contact},Alex DM,${phone.replace('+1', '')},Boston,MA,B,88,Opened,HVAC,Eastern,new,lead,${referral},2.5`,
    ].join('\n');

    const body = await importCsv(request, csv);
    expect(body.import.added).toBe(1);
    const extra = body.import.extra_columns as { key: string; label: string }[];
    const extraKeys = new Set((extra || []).map((col) => col.key));
    expect(extraKeys.has('referral_source')).toBe(true);
    expect(extraKeys.has('lot_size_acres')).toBe(true);

    const { lead, import_columns } = await findLeadInCatalog(
      request,
      (row) => row.contact_name === contact,
    );
    expect(lead.city).toBe('Boston');
    expect(lead.category).toBe('HVAC');
    expect(lead.import_fields?.referral_source).toBe(referral);
    expect(lead.import_fields?.lot_size_acres).toBe('2.5');
    const columnLabels = import_columns.map((col) => col.label);
    expect(columnLabels).toEqual(expect.arrayContaining(['Referral source', 'Lot size acres']));

    await openAppShell(page);
    await reloadApp(page);
    await goToProspectsTab(page);

    const stateFilter = page.locator('#stateFilter');
    if (await stateFilter.count()) {
      await stateFilter.selectOption('MA');
      await page.waitForTimeout(400);
    }
    const search = page.locator('#searchInput');
    await search.fill(contact);

    const row = page.locator(`#tableBody tr[data-lead-id="${lead.id}"]`);
    await expect(row).toBeVisible({ timeout: 20_000 });

    await expect(row.locator('input.cell-editor[aria-label*="City"]')).toHaveValue('Boston');
    await expect(row.locator('input.cell-editor[aria-label*="Signal"]')).toHaveValue('Opened');

    await expect(page.locator('#tableHead th', { hasText: 'Referral source' })).toBeVisible();
    await expect(page.locator('#tableHead th', { hasText: 'Lot size acres' })).toBeVisible();

    await expect(row.locator('input.cell-editor[aria-label*="Referral source"]')).toHaveValue(referral);
    await expect(row.locator('input.cell-editor[aria-label*="Lot size acres"]')).toHaveValue('2.5');
  });
});