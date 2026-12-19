import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const password = process.env.SPORTSYNC_DASHBOARD_PASSWORD;
const id = process.env.SPORTSYNC_DASHBOARD_ID;
const widths = [1920, 1440, 1280, 1024, 768, 390, 360, 320];

async function login(page: Page, role: string, destination = '/account') {
  await page.goto(destination);
  await expect(page).toHaveURL(/\/login\?next=/);
  await page.getByLabel('Email').fill(process.env['SPORTSYNC_DASHBOARD_' + role]!);
  await page.getByLabel('Password', { exact: true }).fill(password!);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(destination);
}

async function scan(page: Page) {
  const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  expect(result.violations.map((finding) => finding.id)).toEqual([]);
}

async function checkWidths(page: Page) {
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth), { message: String(width) }).toBeLessThanOrEqual(width);
  }
}

test('customer operational overview, empty states and existing member navigation', async ({ page }) => {
  test.skip(!id || !password, 'Requires local dashboard fixtures.');
  await login(page, 'CUSTOMER');
  await expect(page.getByRole('heading', { name: 'Customer', exact: true })).toBeVisible();
  await expect(page.getByText('No records to show.').first()).toBeVisible();
  await expect(page.getByRole('link', { name: 'My equipment', exact: true })).toHaveAttribute('href', '/account/equipment');
  await expect(page.getByRole('link', { name: 'My events', exact: true })).toHaveAttribute('href', '/account/events');
  await checkWidths(page);
  for (const theme of ['dark', 'light', 'system']) {
    await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'dark' });
    await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme === 'light' ? 'light' : 'dark');
    await scan(page);
  }
  const actions = page.getByRole('navigation', { name: 'Operational quick actions' });
  for (const [name, path] of [['Find a facility', '/facilities'], ['Explore training', '/programmes'],
    ['Browse equipment', '/equipment'], ['Browse events', '/events']]) {
    await actions.getByRole('link', { name, exact: true }).focus();
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(path);
    await page.goBack();
    await expect(actions).toBeVisible();
  }
  await page.goto('/account?role=platform');
  await expect(page.getByRole('alert')).toContainText('role is unavailable');
  await page.getByRole('button', { name: 'Reset dashboard selection' }).click();
  await expect(page.getByRole('heading', { name: 'Customer', exact: true })).toBeVisible();
});

test('scoped coach, reception, sales, venue and platform views', async ({ browser, baseURL }) => {
  test.skip(!id || !password, 'Requires local dashboard fixtures.');
  test.setTimeout(90000);
  for (const [role, heading, action, href] of [
    ['COACH', 'Coach', 'Assigned attendance', '/account/coaching/attendance'],
    ['DESK', 'Reception', 'Training check-in & pass lookup', '/staff/coaching/check-in'],
    ['SALES', 'Sales', 'Membership commerce', '/commerce'],
    ['ADMIN', 'Venue administration', 'Training calendar', '/staff/coaching/schedule'],
    ['PLATFORM', 'Platform administration', 'Review staff and venue roles', '/account?role=platform&staff=1'],
  ]) {
    const context = await browser.newContext({ baseURL, viewport: { width: 390, height: 900 }, hasTouch: true });
    try {
      const page = await context.newPage();
      const actions = page.getByRole('navigation', { name: 'Operational quick actions' });
      await login(page, role, role === 'ADMIN' ? '/account?role=admin&venue=demo-velocity-arena' : '/account');
      await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible();
      await expect(actions.getByRole('link', { name: action, exact: true })).toHaveAttribute('href', href);
      if (role === 'ADMIN') {
        await page.getByRole('combobox', { name: 'Venue context' }).selectOption('dashboard-' + id);
        await expect(page.locator('.operational-heading p')).toHaveText('Dashboard rehearsal venue');
        await expect(page.getByText('No records to show.').first()).toBeVisible();
        await checkWidths(page);
        await scan(page);
        await page.getByRole('combobox', { name: 'Dashboard role' }).selectOption('sales_executive');
        await expect(page.getByRole('heading', { name: 'Sales', exact: true })).toBeVisible();
        await expect(page.getByRole('combobox', { name: 'Venue context' }).locator('option')).toHaveCount(1);
      }
      if (role === 'PLATFORM') {
        await expect(page.getByRole('heading', { name: 'Operational activity by venue' })).toBeVisible();
        await actions.getByRole('link', { name: action, exact: true }).click();
        await expect(page.getByRole('heading', { name: 'Active venue role grants' })).toBeVisible();
        await page.getByRole('combobox', { name: 'Venue context' }).selectOption('demo-velocity-arena');
        await expect(actions.getByRole('link', { name: 'Training calendar', exact: true })).toBeVisible();
      }
      if (role === 'SALES') await expect(page.getByText('Submitted claims from another recorder')).toHaveCount(0);
      if (role === 'DESK') {
        await actions.getByRole('link', { name: action, exact: true }).tap();
        await expect(page).toHaveURL(href);
      }
    } finally { await context.close(); }
  }
});
