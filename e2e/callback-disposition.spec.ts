import { test, expect } from '@playwright/test';
import { openAppShell } from './helpers';

test.describe('Callback disposition button', () => {
  test('dialer CRM row shows Callback with schedule picker trigger', async ({ page }) => {
    await openAppShell(page);
    const crmButtons = page.locator('#crmStatusButtons');
    await expect(crmButtons).toBeVisible();
    const callback = crmButtons.getByRole('button', { name: 'Callback', exact: true });
    await expect(callback).toBeVisible();
    await expect(callback).toHaveAttribute('data-callback-schedule', 'true');
    await expect(callback).toHaveAttribute('aria-haspopup', 'dialog');
  });

  test('Callback opens calendar and time picker popover', async ({ page }) => {
    await openAppShell(page);
    const callback = page.locator('#crmStatusButtons').getByRole('button', { name: 'Callback', exact: true });
    if (await callback.isDisabled()) {
      test.skip(true, 'No queue prospect — cannot open scheduler');
    }
    await callback.click();
    const popover = page.locator('.callback-schedule-popover');
    await expect(popover).toBeVisible();
    await expect(popover.getByRole('grid', { name: 'Choose date' })).toBeVisible();
    await expect(popover.getByRole('listbox', { name: 'Choose time' })).toBeVisible();
    await popover.getByRole('button', { name: 'Cancel' }).click();
    await expect(popover).toBeHidden();
  });
});