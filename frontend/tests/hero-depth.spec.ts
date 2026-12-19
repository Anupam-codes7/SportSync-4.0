import { expect, test, type Page } from '@playwright/test';

async function heroTransforms(page: Page, offset: number) {
  await page.evaluate(async (top) => {
    scrollTo({ top, behavior: 'instant' });
    await new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
  }, offset);
  return page.locator('.hero-lanes, .arena-geometry, .arena-outline, .arena-athlete img').evaluateAll(layers =>
    layers.map(layer => getComputedStyle(layer).transform));
}

test('wide hero moves its graphic planes independently and retains a filled static fallback', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  const hero = page.getByRole('region', { name: 'Every game. One ecosystem.' });
  await expect(hero.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(hero.getByRole('link', { name: 'Find your arena' })).toHaveAttribute('href', '/facilities');
  await expect(hero.getByRole('link', { name: 'Explore SportSync' })).toHaveAttribute('href', '/#home-ecosystem');
  await expect(hero.getByText('PLAY', { exact: true })).toHaveAttribute('aria-hidden', 'true');

  const before = await heroTransforms(page, 0);
  const moving = await heroTransforms(page, 230);
  expect(moving.every((transform, index) => transform !== before[index])).toBeTruthy();
  expect(new Set(moving).size).toBe(4);
  expect(await heroTransforms(page, 0)).toEqual(before);

  await page.emulateMedia({ reducedMotion: 'reduce' });
  expect(await heroTransforms(page, 230)).toEqual(['none', 'none', 'none', 'none']);
  await expect(hero.locator('.arena-outline')).toHaveCSS('color', 'rgb(38, 61, 137)');
  await page.getByRole('combobox', { name: 'Colour theme' }).selectOption('light');
  await expect(hero.locator('.arena-outline')).toHaveCSS('color', 'rgb(61, 88, 145)');
});

test('mobile hero keeps just the middle track layer moving', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  const before = await heroTransforms(page, 0);
  const after = await heroTransforms(page, 230);
  expect(after[1]).not.toBe(before[1]);
  expect([after[0], after[2], after[3]]).toEqual(['none', 'none', 'none']);
  await expect(page.locator('.arena-athlete img')).toBeVisible();
  await expect(page.locator('.arena-perspective')).toBeHidden();
});
