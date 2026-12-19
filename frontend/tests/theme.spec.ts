import { expect, test } from '@playwright/test';

test('saved system theme reaches the page and browser chrome before React starts', async ({ page }) => {
  const hydrationErrors: string[] = [];
  page.on('pageerror', (error) => hydrationErrors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') hydrationErrors.push(message.text());
  });
  await page.emulateMedia({ colorScheme: 'light' });
  await page.addInitScript(() => {
    if (!localStorage.getItem('sportsync-theme')) localStorage.setItem('sportsync-theme', 'system');
  });

  let resumeClient = () => {};
  const clientPaused = new Promise<void>((resolve) => { resumeClient = resolve; });
  await page.route(/\/(?:src\/main\.tsx|assets\/index-[^/]+\.js)(?:\?|$)/, async (route) => {
    await clientPaused;
    await route.continue();
  });
  const root = page.locator('html');
  const chrome = page.locator('meta[name="theme-color"]');
  const picker = page.getByRole('combobox', { name: 'Colour theme' });

  try {
    await page.goto('/', { waitUntil: 'commit' });
    await expect(root).toHaveAttribute('data-theme', 'light');
    await expect(root).toHaveCSS('background-color', 'rgb(245, 245, 240)');
    await expect(chrome).toHaveAttribute('content', /^#f5f5f0$/i);
    await page.waitForFunction(() => document.readyState !== 'loading');
    // Production includes pre-rendered navigation. Development renders it on the client.
    if (await picker.count()) await expect(picker).toHaveValue('system');
  } finally {
    resumeClient();
  }

  await expect(picker).toHaveValue('system');
  await page.emulateMedia({ colorScheme: 'dark' });
  await expect(root).toHaveCSS('background-color', 'rgb(9, 11, 16)');
  await expect(chrome).toHaveAttribute('content', /^#090b10$/i);
  await picker.selectOption('light');
  await page.reload();
  await expect(picker).toHaveValue('light');
  await expect(root).toHaveCSS('background-color', 'rgb(245, 245, 240)');
  expect(hydrationErrors).toEqual([]);
});
