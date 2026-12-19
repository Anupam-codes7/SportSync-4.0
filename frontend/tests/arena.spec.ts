import { expect, test } from '@playwright/test';
import type { CatalogueResponse } from '../src/catalogue/data';

test('the hero shares live catalogue counts with the gallery', async ({ page }) => {
  const catalogue = page.waitForResponse((response) => new URL(response.url()).pathname === '/api/v1/sports/');
  await page.goto('/');
  const response = await catalogue;
  expect(response.ok()).toBe(true);
  const { sports, categories } = await response.json() as CatalogueResponse;
  const hero = page.locator('.hero');
  await expect(hero.locator('.arena-facts dd')).toHaveText([String(sports.length), String(categories.length)]);
  await page.locator('#home-sports').scrollIntoViewIfNeeded();
  await expect(page.getByLabel('Preview sport').locator('option')).toHaveCount(sports.length);
  await expect(hero.getByRole('tablist')).toHaveCount(0);
  await expect(page.locator('.ticker, .hero-spotlight')).toHaveCount(0);
});

test('hero artwork and destinations work while the catalogue request is pending', async ({ page }) => {
  let release = () => {};
  const held = new Promise<void>((resolve) => { release = resolve; });
  await page.route((url) => url.pathname === '/api/v1/sports/', async (route) => {
    await held;
    await route.continue();
  });
  try {
    await page.goto('/');
    const hero = page.locator('.hero');
    await expect(hero.getByRole('heading')).toHaveText(/Every game\.\s*One ecosystem\./i);
    await expect(hero.getByRole('link', { name: 'Find your arena' })).toHaveAttribute('href', '/facilities');
    await expect(hero.getByRole('link', { name: 'Explore SportSync' })).toHaveAttribute('href', '/#home-ecosystem');
    await expect(hero.getByRole('img')).toHaveJSProperty('complete', true);
    await expect(hero.locator('.arena-facts')).toHaveCount(0);
  } finally {
    release();
  }
  await expect(page.locator('.arena-facts')).toBeVisible();
});

test('keyboard activation reaches the journey and facilities', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  const hero = page.locator('.hero');
  await hero.getByRole('link', { name: 'Explore SportSync' }).press('Enter');
  await expect(page.locator('#home-ecosystem')).toBeFocused();
  await hero.getByRole('link', { name: 'Find your arena' }).press('Enter');
  await expect(page).toHaveURL(/\/facilities$/);
  await expect(page.getByRole('heading', { name: 'Find your arena.', level: 1 })).toBeVisible();
});

test('the Volt strip pauses by keyboard, offscreen and with reduced motion', async ({ page }) => {
  await page.goto('/');
  const strip = page.getByRole('region', { name: 'SportSync campaign' });
  const track = strip.locator('.volt-strip-track');
  await strip.scrollIntoViewIfNeeded();
  await expect(track).toHaveCSS('animation-play-state', 'running');
  await strip.getByRole('button', { name: 'Pause campaign strip' }).press('Enter');
  await expect(strip.getByRole('button', { name: 'Play campaign strip' })).toBeFocused();
  await expect(track).toHaveCSS('animation-play-state', 'paused');
  await strip.getByRole('button', { name: 'Play campaign strip' }).press('Enter');
  await page.locator('#home-sports').scrollIntoViewIfNeeded();
  await expect(strip).toHaveAttribute('data-visible', 'false');
  await expect(track).toHaveCSS('animation-play-state', 'paused');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(strip.locator('.volt-strip-static')).toBeVisible();
  await expect(strip.getByRole('button')).toHaveCount(0);
});
