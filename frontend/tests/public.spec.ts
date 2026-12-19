import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('desktop hero, themes, keyboard selection and reduced motion', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.emulateMedia({ colorScheme: 'light' });
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Every game\.\s*One ecosystem\./i);
  const hero = page.locator('.hero');
  const arena = hero.getByRole('link', { name: 'Find your arena' });
  await arena.focus();
  await expect(arena).toHaveCSS('background-color', 'rgb(209, 255, 61)');
  await page.keyboard.press('Tab');
  await expect(hero.getByRole('link', { name: 'Explore SportSync' })).toBeFocused();
  const theme = page.getByRole('combobox', { name: 'Colour theme' });
  await theme.selectOption('light');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await page.reload();
  await expect(theme).toHaveValue('light');
  await theme.selectOption('system');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await page.emulateMedia({ colorScheme: 'dark' });
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(page.locator('.arena-athlete')).toHaveCSS('animation-name', 'none');
  await expect(page.getByRole('button', { name: /ticker/i })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('mobile catalogue search, filters, sorting and detail use MySQL-backed data', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/sports');
  await expect(page.getByRole('status')).toHaveText('24 sports');
  await page.getByRole('combobox', { name: 'Sort by' }).selectOption('-name');
  await expect(page.locator('.catalogue-grid h3').first()).toHaveText('Yoga');
  await page.getByRole('searchbox').fill('rhythm');
  await page.getByRole('combobox', { name: 'Discipline' }).selectOption('Aquatics');
  await expect(page.getByRole('status')).toHaveText('1 sport');
  await expect(page).toHaveURL(/category=Aquatics/);
  await page.reload();
  await expect(page.getByRole('searchbox')).toHaveValue('rhythm');
  await page.getByRole('link', { name: /aquatics swimming/i }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Swimming');
  await expect(page.getByRole('listitem').filter({ hasText: 'Goggles' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.goto('/sports?q=unlisted-discipline');
  await expect(page.getByRole('heading', { name: 'No matching sports' })).toBeVisible();
  await page.getByRole('button', { name: 'Clear filters' }).click();
  await expect(page.getByRole('status')).toHaveText('24 sports');
  await page.goto('/sports/nonexistent');
  await expect(page.getByRole('heading', { name: 'Sport not found' })).toBeVisible();
});

test('homepage fits a 320px viewport without horizontal scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 });
  await page.goto('/');
  await expect(page.getByRole('img', { name: 'An Indian woman and man sprinting' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
});

test('public pages have no automated WCAG A/AA violations in either theme', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  for (const [route, heading] of [['/', 'Find your game.'], ['/sports', 'Find your sport.'], ['/sports/athletics', 'About athletics']]) {
    await page.goto(route);
    await expect(page.getByRole('heading', { name: heading })).toBeVisible();
    if (route === '/') await expect(page.getByRole('img', { name: 'An Indian woman and man sprinting' })).toBeVisible();
    await expect(page.locator('img[src]').first()).toHaveJSProperty('complete', true);
    for (const theme of ['dark', 'light']) {
      await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
      await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
      await page.evaluate(async () => {
        await document.fonts.ready;
        await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
      });
      const report = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
      expect(report.violations.map((entry) => ({ id: entry.id, nodes: entry.nodes.map((node) => node.target) }))).toEqual([]);
    }
  }
});
