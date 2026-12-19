import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const password = process.env.SPORTSYNC_DASHBOARD_PASSWORD;
const id = process.env.SPORTSYNC_DASHBOARD_ID;
const widths = [1920, 1440, 1280, 1024, 768, 390, 360, 320];

async function login(page: Page, role: string, path: string) {
  await page.goto(path);
  await expect(page).toHaveURL(/\/login\?next=/);
  await page.getByLabel('Email').fill(process.env['SPORTSYNC_DASHBOARD_' + role]!);
  await page.getByLabel('Password', { exact: true }).fill(password!);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(path);
}

test('authorized report charts, filtered CSV and print layout', async ({ page }) => {
  test.skip(!id || !password, 'Requires isolated reporting fixtures.');
  test.setTimeout(80000);
  await login(page, 'ADMIN', '/account');
  await page.goto('/account?role=admin');
  await page.getByRole('link', { name: 'Historical analytics', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Executive overview' })).toBeVisible();
  await page.getByRole('combobox', { name: 'Analytics venue' }).selectOption('demo-velocity-arena');
  await page.getByRole('combobox', { name: 'Report', exact: true }).selectOption('financial');
  await expect(page.getByRole('heading', { name: 'Financial summaries' })).toBeVisible();
  const collection = page.locator('.report-metrics section').filter({ has: page.getByRole('heading', { name: 'Verified membership collections', exact: true }) });
  const data = await page.request.get('/api/v1/analytics/?role=admin&venue=demo-velocity-arena&report=financial');
  const body = await data.json();
  const metric = body.metrics.find((entry: { label: string }) => entry.label === 'Verified membership collections');
  expect(BigInt(metric.value)).toBeGreaterThan(0n);
  const exact = BigInt(metric.value);
  await expect(collection.locator('.report-value')).toHaveText('₹' + (exact / 100n).toLocaleString('en-IN') + '.' + (exact % 100n).toString().padStart(2, '0'));
  await expect(collection).toContainText('actual receipt date');
  await page.getByText('Read daily values', { exact: true }).first().focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('table', { name: 'Verified membership collections by day', exact: true })).toBeVisible();
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: 'Download CSV' }).click()]);
  expect(download.suggestedFilename()).toMatch(/^sportsync-financial-/);
  const stream = await download.createReadStream();
  expect(stream).toBeTruthy();
  let csv = '';
  for await (const chunk of stream!) csv += chunk.toString();
  expect(csv).toContain('Verified membership collections,' + metric.value + ',inr_minor');
  expect(csv).toContain('Velocity Arena Demo');
  await page.emulateMedia({ media: 'print', reducedMotion: 'reduce' });
  await expect(page.getByRole('link', { name: 'Download CSV' })).toBeHidden();
  await expect(page.getByRole('heading', { name: 'Financial summaries' })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeHidden();
  await expect(page.locator('.print-report-brand')).toBeVisible();
  const printable = await page.pdf({ preferCSSPageSize: true });
  expect(printable.subarray(0, 5).toString()).toBe('%PDF-');
  expect(printable.length).toBeGreaterThan(1000);
  await page.emulateMedia({ media: 'screen', reducedMotion: 'reduce', colorScheme: 'dark' });
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  for (const theme of ['dark', 'light', 'system']) {
    await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme === 'light' ? 'light' : 'dark');
    const axe = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(axe.violations.map(({ id }) => id), theme).toEqual([]);
  }
  await page.getByRole('combobox', { name: 'Reporting period' }).selectOption('custom');
  await page.getByLabel('From date').fill('2001-01-01');
  await page.getByLabel('Through date').fill('2001-01-07');
  await page.getByRole('button', { name: 'Apply reporting filters' }).click();
  await expect(collection.locator('.report-value')).toHaveText('₹0.00');
  await expect(page.getByText('No recorded activity in this period.').first()).toBeVisible();
  await page.getByRole('combobox', { name: 'Analytics venue' }).selectOption('dashboard-' + id);
  await expect(page.locator('.report-title')).toContainText('Dashboard rehearsal venue');
});

test('customer denial and scoped sales and coach sections', async ({ browser, baseURL }) => {
  test.skip(!id || !password, 'Requires isolated reporting fixtures.');
  for (const role of ['CUSTOMER', 'SALES', 'COACH']) {
    const browserContext = await browser.newContext({ baseURL, hasTouch: true, viewport: { width: 390, height: 844 } });
    try {
      const page = await browserContext.newPage();
      await login(page, role, '/staff/analytics');
      if (role === 'CUSTOMER') {
        await expect(page.getByRole('alert')).toContainText('analytics role is unavailable');
        await expect(page.getByRole('link', { name: 'Download CSV' })).toHaveCount(0);
      } else {
        const reports = page.getByRole('combobox', { name: 'Report', exact: true });
        await expect(reports).toBeVisible();
        expect(await reports.locator('option').allTextContents()).toEqual(role === 'SALES' ? ['Sales'] : ['Training', 'Attendance']);
        if (role === 'COACH') {
          await reports.selectOption('attendance');
          await expect(page.getByRole('heading', { name: 'Attendance', exact: true })).toBeVisible();
          await expect(page.locator('.report-metrics section').filter({ hasText: 'Attendance rate' })).toContainText('Unavailable');
        }
        const forbidden = await page.request.get('/api/v1/analytics/export/?report=financial');
        expect(forbidden.status()).toBe(403);
      }
    } finally { await browserContext.close(); }
  }
});
