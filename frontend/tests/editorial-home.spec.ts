import { expect, test, type Page } from '@playwright/test';

async function scrollTagline(page: Page, progress: number) {
  await page.locator('#home-tagline').evaluate(async (section, value) => {
    const bounds = section.getBoundingClientRect();
    const entryDistance = Math.min(bounds.height, innerHeight);
    window.scrollTo({ top: scrollY + bounds.top - innerHeight + entryDistance * value, behavior: 'instant' });
    await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
  }, progress);
  return page.locator('.tagline-word').evaluateAll(words => words.map(word => getComputedStyle(word).color));
}

test('the editorial tagline illuminates in reading order and reverses with native scroll', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByRole('heading', {
    name: /every athlete\. every arena\. every ambition\. one sportsync\./i,
  })).toBeAttached();
  await page.locator('#home-arenas').scrollIntoViewIfNeeded();
  await expect(page.locator('.facility-editorial')).toBeVisible();

  const start = await scrollTagline(page, 0);
  const midway = await scrollTagline(page, .26);
  const end = await scrollTagline(page, .9);
  expect(start).toHaveLength(8);
  expect(midway[0]).toBe(end[0]);
  expect(midway[7]).toBe(start[7]);
  expect(end[7]).toBe('rgb(209, 255, 61)');
  expect(await scrollTagline(page, 0)).toEqual(start);

  await page.emulateMedia({ reducedMotion: 'reduce' });
  expect(await scrollTagline(page, 0)).toEqual(end);
  await expect(page.locator('.tagline-word').first()).toHaveCSS('animation-name', 'none');
});

test('the marketplace story leads to the directory, published profiles and club registration', async ({ page }) => {
  await page.goto('/#home-business');
  const story = page.locator('#home-business');
  await expect(story.getByRole('link', { name: 'Browse sports clubs' })).toHaveAttribute('href', '/clubs');
  await expect(story.getByRole('link', { name: 'Register your club' })).toHaveAttribute('href', '/for-clubs');
  await story.scrollIntoViewIfNeeded();
  const response = await page.request.get('/api/v1/clubs/?limit=1');
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  if (data.clubs[0]) {
    const slug = data.clubs[0].slug;
    const profile = story.getByRole('link', { name: 'View club profile' });
    await expect(profile).toHaveAttribute('href', '/clubs/' + slug);
    await profile.click();
    await expect(page.getByRole('heading', { name: data.clubs[0].name, level: 1 })).toBeVisible();
    await page.goBack();
    await expect(story).toBeVisible();
  }
  await story.getByRole('link', { name: 'Register your club' }).click();
  await expect(page.getByRole('heading', { name: 'Your club. Your game. Your growth.' })).toBeVisible();
});
