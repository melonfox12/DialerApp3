import { test, expect } from '@playwright/test';
import { openAppShell } from './helpers';

test.describe('Dialer disposition buttons', () => {
  test('CRM outcome row shows five disposition labels', async ({ page }) => {
    await openAppShell(page);
    const crmButtons = page.locator('#crmStatusButtons');
    await expect(crmButtons).toBeVisible();
    for (const label of ['Follow up', 'No answer', 'Disqualified', 'Wrong number', 'Booked']) {
      await expect(crmButtons.getByRole('button', { name: label, exact: true })).toBeVisible();
    }
  });
});