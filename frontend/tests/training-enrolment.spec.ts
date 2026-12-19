import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const password = process.env.SPORTSYNC_ENROLMENT_PASSWORD;
const available = process.env.SPORTSYNC_ENROLMENT_SESSION;
const unconfigured = process.env.SPORTSYNC_ENROLMENT_STAFF_SESSION;
const admin = process.env.SPORTSYNC_ENROLMENT_ADMIN;
const coach = process.env.SPORTSYNC_ENROLMENT_COACH;
const first = process.env.SPORTSYNC_ENROLMENT_FIRST_CUSTOMER;
const second = process.env.SPORTSYNC_ENROLMENT_SECOND_CUSTOMER;
const assisted = process.env.SPORTSYNC_ENROLMENT_ASSISTED_CUSTOMER;
const widths = [1920, 1440, 1280, 1024, 768, 390, 360, 320];

async function login(page: Page, email: string, path: string, link = false) {
  await page.goto(path);
  if (link) await page.getByRole('link', { name: 'Sign in to enrol' }).click();
  await expect(page).toHaveURL(/\/login\?next=/);
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password!);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(path);
}

async function checkWidths(page: Page) {
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth), { message: `width ${width}` }).toBeLessThanOrEqual(width);
  }
}

test('public programme shows real training seats and the detail respects themes and reduced motion', async ({ page }) => {
  await page.goto('/programmes');
  await page.getByRole('link', { name: 'View First Touch Under Pressure' }).click();
  const configured = page.locator('.schedule-card').filter({ hasText: /seat[s]? available of/ }).first();
  await expect(configured).toContainText('Football pitch');
  await configured.getByRole('link', { name: /Session details/ }).click();
  await expect(page.getByRole('heading', { name: 'Session availability' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Sign in to enrol' })).toBeVisible();
  await checkWidths(page);
  await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'dark' });
  expect(await page.getByRole('link', { name: 'Sign in to enrol' }).evaluate(
    (link) => parseFloat(getComputedStyle(link).transitionDuration),
  )).toBeLessThan(.01);
  for (const theme of ['dark', 'light', 'system']) {
    await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme === 'light' ? 'light' : 'dark');
    const audit = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(audit.violations.map((item) => ({ id: item.id, targets: item.nodes.map((node) => node.target) })), theme).toEqual([]);
  }
});

test('live customers confirm, explicitly waitlist after stale availability, cancel and see promotion', async ({ page, browser, baseURL }) => {
  test.skip(!available || !first || !second || !password, 'Requires isolated local enrolment accounts.');
  test.setTimeout(70_000);
  const path = '/training/sessions/' + available;
  const otherContext = await browser.newContext({ baseURL, hasTouch: true, viewport: { width: 390, height: 844 } });
  try {
    const other = await otherContext.newPage();
    await login(page, first!, path, true);
    await login(other, second!, path, true);
    await other.getByRole('button', { name: 'Enrol now' }).tap();
    const button = page.getByRole('button', { name: 'Enrol now' });
    await button.focus();
    await page.keyboard.press('Enter');
    const confirmation = page.getByRole('dialog', { name: 'Confirm training enrolment' });
    await expect(confirmation.getByRole('button', { name: 'Back' })).toBeFocused();
    await confirmation.getByRole('button', { name: 'Confirm', exact: true }).click();
    await expect(page.getByText('Your enrolment is confirmed.')).toBeVisible();
    await other.getByRole('dialog', { name: 'Confirm training enrolment' }).getByRole('button', { name: 'Confirm', exact: true }).tap();
    await expect(other.getByRole('alert')).toContainText('This session is full');
    await other.getByRole('button', { name: 'Join waitlist' }).tap();
    await other.getByRole('dialog', { name: 'Confirm waitlist entry' }).getByRole('button', { name: 'Confirm', exact: true }).tap();
    await expect(other.getByText('Waitlist position 1')).toBeVisible();
    await page.getByRole('link', { name: 'View enrolment details' }).click();
    const privatePath = new URL(page.url()).pathname;
    expect((await other.request.get('/api/v1/coaching/training/enrolments/' + privatePath.split('/').at(-1) + '/')).status()).toBe(404);
    await page.getByRole('button', { name: 'Cancel enrolment', exact: true }).click();
    await page.getByRole('dialog', { name: 'Confirm enrolment cancellation' }).getByRole('button', { name: 'Confirm', exact: true }).click();
    await expect(page.getByText('Enrolment cancelled.', { exact: true })).toBeVisible();
    await other.goto('/account/training');
    await expect(other.getByText('Promoted from the waitlist')).toBeVisible();
    await expect(other.getByRole('heading', { name: 'Upcoming confirmed' })).toBeVisible();
    await expect(other.getByRole('link', { name: 'Programme', exact: true })).toBeVisible();
    await expect(other.getByRole('link', { name: 'Anika Raval', exact: true })).toBeVisible();
    await checkWidths(other);
  } finally {
    await otherContext.close();
  }
});

test('live venue admin configures capacity, assists a customer and cancels with a reason', async ({ page }) => {
  test.skip(!unconfigured || !admin || !assisted || !password, 'Requires isolated staff and customer accounts.');
  const path = '/staff/coaching/enrolments/' + unconfigured;
  await login(page, admin!, path);
  await expect(page.getByText('0 confirmed · Enrolment capacity pending')).toBeVisible();
  await page.getByRole('spinbutton', { name: 'Enrolment capacity' }).fill('1');
  await page.getByRole('button', { name: 'Save capacity' }).click();
  await expect(page.getByText('Capacity updated.', { exact: true })).toBeVisible();
  await page.getByLabel('Customer email').fill(assisted!);
  await page.getByRole('button', { name: 'Find verified customer' }).click();
  await page.getByRole('button', { name: 'Enrol now' }).click();
  await page.getByRole('dialog', { name: 'Confirm training enrolment' }).getByRole('button', { name: 'Confirm', exact: true }).click();
  await expect(page.getByText('Customer enrolment confirmed.', { exact: true })).toBeVisible();
  const roster = page.getByRole('table', { name: 'Session enrolments' });
  await expect(roster).toContainText('Assisted Athlete');
  await checkWidths(page);
  await page.getByRole('button', { name: 'Cancel place for Assisted Athlete' }).click();
  const dialog = page.getByRole('dialog', { name: 'Cancel place for Assisted Athlete' });
  await dialog.getByLabel('Cancellation reason').fill('Synthetic staff workflow verification');
  await dialog.getByRole('button', { name: 'Confirm', exact: true }).click();
  await expect(page.getByText('Customer place cancelled.', { exact: true })).toBeVisible();
  await roster.getByRole('row', { name: /Assisted Athlete/ }).locator('summary').click();
  await expect(roster).toContainText('Synthetic staff workflow verification');
});

test('live coach reads a minimal confirmed roster and cannot manage capacity', async ({ page }) => {
  test.skip(!coach || !password || !available, 'Requires a provisioned local coach and assigned session.');
  const path = '/account/coaching/rosters/' + available;
  await login(page, coach!, path);
  await expect(page.getByRole('heading', { name: 'Confirmed participants' })).toBeVisible();
  const response = await page.request.get('/api/v1/coaching/me/sessions/' + available + '/roster/');
  expect(response.ok()).toBe(true);
  const roster = await response.json();
  expect(roster.participants).toContainEqual({ name: 'Second Athlete' });
  expect(roster.participants.every((item: object) => Object.keys(item).join() === 'name')).toBe(true);
  await expect(page.getByRole('button', { name: 'Save capacity' })).toHaveCount(0);
  expect((await page.request.get('/api/v1/coaching/staff/enrolment/sessions/' + available + '/')).status()).toBe(403);
  await checkWidths(page);
});
