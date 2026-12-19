import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const athlete = process.env.SPORTSYNC_PROGRESS_ATHLETE;
const empty = process.env.SPORTSYNC_PROGRESS_EMPTY;
const password = process.env.SPORTSYNC_PROGRESS_PASSWORD;
const widths = [1920, 1440, 1280, 1024, 768, 390, 360, 320];

async function login(page: Page, email: string, path: string) {
  await page.goto(path);
  await expect(page).toHaveURL(/login\?next=/);
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password!);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(path);
}

async function checkWidths(page: Page) {
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth), { message: String(width) }).toBeLessThanOrEqual(width);
  }
}

test('verified participation and original achievement album', async ({ page }) => {
  test.skip(!athlete || !password, 'Requires an isolated synthetic athlete.');
  await login(page, athlete!, '/account');
  await page.getByRole('link', { name: 'My progress' }).click();
  await expect(page.getByRole('heading', { name: 'Athlete Progress Hub' })).toBeVisible();
  await expect(page.locator('dt').filter({ hasText: 'Sessions attended' }).locator('+ dd')).toHaveText(/[1-9]/);
  await expect(page.getByRole('heading', { name: 'Weekly participation' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Monthly participation' })).toBeVisible();
  await checkWidths(page);
  await page.getByRole('link', { name: 'View achievements' }).click();
  const rail = page.locator('.album-rail');
  await expect(rail.getByRole('button', { name: /First Move.*earned/ })).toBeVisible();
  await expect(rail.getByRole('button', { name: /Century Club.*in progress/ })).toBeAttached();
  await page.getByText('Achievement history', { exact: true }).click();
  await expect(page.getByText('Supporting records', { exact: true }).first()).toBeVisible();
  await rail.getByRole('button', { name: /First Move/ }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(rail.getByRole('button', { name: /Getting Started/ })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('progressbar')).toBeVisible();
  await page.setViewportSize({ width: 768, height: 950 });
  await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'dark' });
  await rail.scrollIntoViewIfNeeded();
  const box = (await rail.boundingBox())!;
  const before = await rail.evaluate((element) => element.scrollLeft);
  await page.mouse.move(box.x + box.width - 30, box.y + 90);
  await page.mouse.down();
  await page.mouse.move(box.x + 45, box.y + 90, { steps: 8 });
  await page.mouse.up();
  await expect.poll(() => rail.evaluate((element) => element.scrollLeft)).toBeGreaterThan(before);
  await checkWidths(page);
  for (const theme of ['light', 'dark', 'system']) {
    await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme === 'light' ? 'light' : 'dark');
    const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(result.violations.map((item) => item.id), theme).toEqual([]);
  }
});

test('touch swipes the collection without accessing the other athlete history', async ({ browser, baseURL }) => {
  test.skip(!empty || !password, 'Requires an isolated empty athlete.');
  const context = await browser.newContext({ baseURL, hasTouch: true, viewport: { width: 390, height: 844 } });
  try {
    const page = await context.newPage();
    await login(page, empty!, '/account/progress');
    await expect(page.getByText(/Join a training session to begin/)).toBeVisible();
    await page.getByRole('link', { name: 'View achievements' }).click();
    const rail = page.locator('.album-rail');
    await expect(rail.getByRole('button', { name: /First Move.*locked/ })).toBeVisible();
    const privateDetail = await page.request.get('/api/v1/progress/me/achievements/first-move/');
    expect((await privateDetail.json()).history).toEqual([]);
    await rail.scrollIntoViewIfNeeded();
    const box = (await rail.boundingBox())!;
    const cdp = await context.newCDPSession(page);
    const start = { x: Math.round(box.x + box.width - 28), y: Math.round(box.y + 95), id: 1 };
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [start] });
    for (let index = 1; index <= 7; index++) {
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ ...start, x: start.x - index * 38 }] });
    }
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    await expect.poll(() => rail.evaluate((element) => element.scrollLeft)).toBeGreaterThan(30);
  } finally { await context.close(); }
});
