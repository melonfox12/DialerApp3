import { expect, test } from '@playwright/test';
import { openAppShell } from './helpers';

test.describe('Call script library', () => {
  test('create, rename, switch, and autosave scripts', async ({ page, request }) => {
    await openAppShell(page);

  const panel = page.locator('#callScriptPanel');
  await expect(panel).toBeVisible();
  await expect(panel.locator('#callScriptEditor')).toBeVisible();
  await expect(panel.getByLabel('Choose script')).toBeVisible();

  const editToggle = panel.locator('#callScriptEditToggle');
  const marker = `e2e-script-${Date.now()}`;
  const editor = panel.locator('#callScriptEditor');
  await editToggle.click();
  await editor.fill(`${marker} body one`);

  await expect(page.locator('#callScriptSaveState')).toHaveText(/Saved|Saving/, { timeout: 15_000 });
  await expect.poll(async () => {
    const response = await request.get('/api/call-script');
    if (!response.ok()) return '';
    const data = (await response.json()) as { body?: string };
    return data.body || '';
  }).toContain(marker);

  const picker = panel.getByLabel('Choose script');
  await picker.selectOption({ label: '+ New script' });

  const nameInput = panel.locator('#callScriptName');
  await expect(nameInput).toBeVisible();
  await expect.poll(async () => {
    const response = await request.get('/api/call-script');
    if (!response.ok()) return 0;
    const data = (await response.json()) as { scripts?: unknown[] };
    return (data.scripts || []).length;
  }).toBeGreaterThanOrEqual(2);

  await nameInput.fill('E2E Second');
  await editToggle.click();
  await editor.fill('Second script contents');

  await expect(page.locator('#callScriptSaveState')).toHaveText('Saved', { timeout: 15_000 });
  await expect.poll(async () => {
    const response = await request.get('/api/call-script');
    if (!response.ok()) return '';
    const data = (await response.json()) as { name?: string; body?: string };
    if (data.name !== 'E2E Second') return '';
    return data.body || '';
  }).toBe('Second script contents');

  await picker.selectOption({ label: 'Script 1' });
  await expect(editor).toHaveValue(new RegExp(marker));

  await picker.selectOption({ label: 'E2E Second' });
  await expect(editor).toHaveValue('Second script contents');

  const collapse = page.locator('#prospectNotesCollapse');
  await collapse.click();
  await expect(panel).toBeHidden();
  const expand = page.locator('#prospectNotesExpandTab');
  await expect(expand).toBeVisible();
  await expand.click();
  await expect(panel).toBeVisible();
  });
});