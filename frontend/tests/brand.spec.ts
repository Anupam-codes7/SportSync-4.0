import { expect, test } from '@playwright/test';

test('navigation, footer and versioned browser icons use the Logo 14 runner', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 });
  await page.goto('/sports');
  const homeLinks = page.getByRole('link', { name: 'SportSync home', exact: true });
  await expect(homeLinks).toHaveCount(2);
  await expect(homeLinks.first()).toHaveAttribute('href', '/');
  await expect(homeLinks.first().locator('.brand-artwork')).toHaveAttribute('aria-hidden', 'true');
  const runner = homeLinks.first().locator('.brand-mark [data-part="runner"]');
  await expect(runner).toHaveCount(1);
  await expect(homeLinks.last().locator('.brand-mark [data-part="runner"]')).toHaveAttribute('d', (await runner.getAttribute('d'))!);
  await expect(page.locator('link[rel="icon"][type="image/svg+xml"]')).toHaveAttribute('href', '/favicon.svg?v=14');
  await expect(page.locator('link[rel="apple-touch-icon"]')).toHaveAttribute('sizes', '180x180');

  const touchIcon = await page.request.get('/apple-touch-icon.png');
  expect(touchIcon.ok()).toBe(true);
  expect(touchIcon.headers()['content-type']).toContain('image/png');
  const favicon = await page.request.get('/favicon.svg?v=14');
  expect(favicon.ok()).toBe(true);
  expect(await favicon.text()).toContain(await runner.getAttribute('d'));
  await page.getByRole('combobox', { name: 'Colour theme' }).selectOption('light');
  await expect(runner).toHaveCSS('fill', 'rgb(9, 11, 16)');
  await expect(homeLinks.first().locator('.brand-wordmark [data-part="sync"]').first()).toHaveCSS('fill', 'rgb(65, 99, 0)');
  await homeLinks.first().click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Every game\.\s*One ecosystem\./i);
  await page.setViewportSize({ width: 1024, height: 844 });
  const gallery = page.locator('#home-sports');
  await gallery.scrollIntoViewIfNeeded();
  await gallery.getByLabel('Preview sport').selectOption('badminton');
  const cardTitle = gallery.getByRole('heading', { name: 'Badminton', exact: true });
  await expect(cardTitle).toBeVisible();
  expect(await cardTitle.evaluate(async (title) => {
    await document.fonts.ready;
    const range = document.createRange();
    range.selectNodeContents(title);
    const bounds = title.getBoundingClientRect();
    return Array.from(range.getClientRects()).every((rect) => rect.left >= bounds.left && rect.right <= bounds.right + 1);
  })).toBe(true);
});
