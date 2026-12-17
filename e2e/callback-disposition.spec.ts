import { test, expect } from '@playwright/test';
import { openAppShell } from './helpers';

test.describe('Dialer disposition buttons', () => {
  test('CRM outcome row shows three disposition labels', async ({ page }) => {
    await openAppShell(page);
    const crmButtons = page.locator('#crmStatusButtons');
    await expect(crmButtons).toBeVisible();
    for (const label of ['Callback (timer)', 'Moved up (qualified)', 'Disqualified']) {
      await expect(crmButtons.getByRole('button', { name: label, exact: true })).toBeVisible();
    }
  });
});