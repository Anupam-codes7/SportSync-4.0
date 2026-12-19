import { expect, test } from '@playwright/test';

test('a cold detail route keeps the footer below the viewport while its sport loads', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.addInitScript(() => {
    const footerShifts: number[] = [];
    Object.assign(window, { footerShifts });
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries() as (PerformanceEntry & {
        hadRecentInput: boolean;
        value: number;
        sources: { node: Node | null }[];
      })[]) {
        if (!entry.hadRecentInput && entry.sources.some(({ node }) =>
          (node instanceof Element ? node : node?.parentElement)?.closest('.site-footer'),
        )) footerShifts.push(entry.value);
      }
    }).observe({ type: 'layout-shift', buffered: true });
  });

  let releaseSport!: () => void;
  const sportPending = new Promise<void>((resolve) => { releaseSport = resolve; });
  await page.route('**/api/v1/sports/football/', async (route) => {
    await sportPending;
    await route.continue();
  });
  try {
    await page.goto('/sports/football', { waitUntil: 'domcontentloaded' });
    await expect(page.getByRole('status')).toHaveText('Loading sport…');
    await expect(page.locator('.hero-photo')).toHaveCount(0);
    expect(await page.locator('.site-footer').evaluate((footer) =>
      footer.getBoundingClientRect().top - window.innerHeight,
    )).toBeGreaterThanOrEqual(-1);
  } finally {
    releaseSport();
  }

  await expect(page.getByRole('heading', { level: 1, name: 'Football' })).toBeVisible();
  await expect(page.locator('.sport-detail-related-list')).toBeVisible();
  const shifts = await page.evaluate(async () => {
    await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
    return (window as Window & { footerShifts?: number[] }).footerShifts;
  });
  expect(shifts).toEqual([]);
});
