import { expect, test } from '@playwright/test';

test('catalogue keeps query context and recovers from invalid responses without a reload', async ({ page }) => {
  let requests = 0;
  await page.route(/\/api\/v1\/sports\/\?/, async (route) => {
    if (!new URL(route.request().url()).searchParams.has('q')) {
      return route.fulfill({ json: { sports: [], categories: [] } });
    }
    requests++;
    if (requests === 1) await route.fulfill({ json: { sports: 'invalid' } });
    else await route.fulfill({ json: { sports: [], categories: [] } });
  });
  await page.goto('/sports?q=unlisted');
  await expect(page.getByRole('alert')).toContainText('unexpected');
  const retry = page.getByRole('button', { name: 'Try again' });
  await retry.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'No matching sports' })).toBeVisible();
  await expect(page.getByRole('searchbox')).toHaveValue('unlisted');
  expect(requests).toBe(2);
  await page.getByRole('button', { name: 'Clear filters' }).click();
  await expect(page.getByRole('searchbox')).toBeFocused();
  await expect(page.getByRole('heading', { name: 'No sports published yet' })).toBeVisible();
});

test('detail distinguishes network failure, recovery and an unavailable sport', async ({ page }) => {
  await page.route('**/api/v1/sports/football/', route => route.abort(), { times: 1 });
  await page.goto('/sports/football');
  await expect(page.getByRole('alert')).toContainText('couldn’t connect');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('heading', { name: 'Football', exact: true })).toBeVisible();
  await page.goto('/sports/unlisted-sport');
  await expect(page.getByRole('heading', { name: 'Sport not found' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Try again' })).toHaveCount(0);
});

test('a pending query loses its stale cards and does not overwrite the next query', async ({ page }) => {
  let release!: () => void;
  const hold = new Promise<void>((resolve) => { release = resolve; });
  await page.route('**/api/v1/sports/?q=football', async (route) => {
    await hold;
    await route.continue().catch(() => {});
  });
  await page.goto('/sports');
  await expect(page.getByRole('status')).toHaveText('24 sports');
  try {
    await page.getByRole('searchbox').fill('football');
    await expect(page.getByRole('status')).toHaveText('Updating sports…');
    await expect(page.locator('.sport-card')).toHaveCount(0);
    await page.getByRole('searchbox').fill('one length');
    await expect(page.locator('.sport-card h3')).toHaveText('Swimming');
  } finally {
    release();
  }
  await expect(page.locator('.sport-card h3')).toHaveText('Swimming');
});

test('leaving a pending detail request preserves the destination', async ({ page }) => {
  let release!: () => void;
  const hold = new Promise<void>((resolve) => { release = resolve; });
  await page.route('**/api/v1/sports/football/', async (route) => {
    await hold;
    await route.continue().catch(() => {});
  });
  await page.goto('/sports/football', { waitUntil: 'domcontentloaded' });
  try {
    await expect(page.getByRole('status')).toHaveText('Loading sport…');
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Sports' }).click();
    await expect(page.getByRole('heading', { name: 'Find your sport.' })).toBeVisible();
  } finally {
    release();
  }
  await expect(page.getByRole('status')).toHaveText('24 sports');
  await expect(page).toHaveURL(/\/sports$/);
});

test('a related-sports failure can recover to a legitimate empty state', async ({ page }) => {
  let requests = 0;
  await page.route(/\/api\/v1\/sports\/\??$/, async (route) => {
    requests++;
    if (requests === 1) await route.fulfill({ status: 503 });
    else await route.fulfill({ json: { sports: [], categories: [] } });
  });
  await page.goto('/sports/football');
  const related = page.getByRole('navigation', { name: 'Explore more sports' });
  await expect(related.getByRole('alert')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Football', exact: true })).toBeVisible();
  await related.getByRole('button', { name: 'Try again' }).click();
  await expect(related.getByText('No other sports are published yet.')).toBeVisible();
  expect(requests).toBe(2);
});
