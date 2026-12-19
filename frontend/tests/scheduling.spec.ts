import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const base = '/api/v1/coaching/';
const workspace = '/staff/coaching/schedule';
const adminEmail = process.env.SPORTSYNC_SCHEDULE_BROWSER_ADMIN;
const coachEmail = process.env.SPORTSYNC_SCHEDULE_BROWSER_COACH;
const password = process.env.SPORTSYNC_SCHEDULE_BROWSER_PASSWORD;
const batchName = process.env.SPORTSYNC_SCHEDULE_BROWSER_BATCH;
const widths = [1920, 1440, 1280, 1024, 768, 390, 360, 320];

async function signIn(page: Page, email: string, next: string) {
  await page.goto(next);
  await expect(page).toHaveURL(/\/login\?next=/);
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password!);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(next);
}

async function checkWidths(page: Page) {
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth), { message: `width ${width}` }).toBeLessThanOrEqual(width);
  }
}

function fixtureDates(today: string) {
  const dates: string[] = [];
  const cursor = new Date(today + 'T12:00:00Z');
  cursor.setUTCDate(cursor.getUTCDate() + 17);
  while (dates.length < 2) {
    if (cursor.getUTCDay() !== 0) dates.push(cursor.toISOString().slice(0, 10));
    cursor.setUTCDate(cursor.getUTCDate() + 1);
  }
  return dates;
}

test('published programme and coach schedule show real sessions with accessible responsive layouts', async ({ page }) => {
  await page.goto('/programmes');
  await page.getByRole('link', { name: 'View First Touch Under Pressure' }).click();
  const cards = page.locator('.schedule-card');
  await expect(cards).toHaveCount(2);
  await expect(cards.first()).toContainText('Asia/Kolkata');
  await expect(cards.first()).toContainText('Anika Raval');
  await expect(cards.first()).toContainText('Football pitch');
  await expect(cards.first()).toContainText('Demo session');
  await expect(page.getByRole('heading', { name: 'Upcoming training sessions' })).toBeVisible();
  await expect(page.getByRole('link', { name: /Session details for First Touch Under Pressure/ })).toHaveCount(2);
  await checkWidths(page);
  await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'dark' });
  expect(await cards.first().evaluate((card) => parseFloat(getComputedStyle(card).transitionDuration))).toBeLessThan(.01);
  for (const theme of ['dark', 'light', 'system']) {
    await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme === 'light' ? 'light' : 'dark');
    const audit = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(audit.violations.map((item) => ({ id: item.id, targets: item.nodes.map((node) => node.target) })), theme).toEqual([]);
  }
  await page.getByRole('link', { name: 'Anika Raval', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Upcoming training sessions' })).toBeVisible();
  await expect(cards).toHaveCount(2);
  await checkWidths(page);
});

test('venue admin previews recurrence, schedules and reschedules a session, and releases customer availability', async ({ page }) => {
  test.skip(!adminEmail || !password || !batchName, 'Requires an isolated local schedule fixture account.');
  test.setTimeout(70_000);
  await signIn(page, adminEmail!, workspace);
  await expect(page.getByRole('heading', { name: 'Operational calendar' })).toBeVisible();
  const options = await (await page.request.get(base + 'staff/schedule/options/')).json();
  const venue = options.venues.find((item: { slug: string }) => item.slug === 'demo-velocity-arena');
  const [first, second] = fixtureDates(venue.today);
  await page.getByText('Manage training batches', { exact: true }).click();
  await page.getByRole('combobox', { name: 'Training programme' }).selectOption({ label: 'First Touch Under Pressure · Velocity Arena Demo' });
  await page.getByLabel('Batch name').fill(batchName!);
  await page.getByRole('button', { name: 'Create batch' }).click();
  await expect(page.getByText('Training batch created.')).toBeVisible();
  await page.getByRole('button', { name: 'New sessions' }).click();
  await expect(page.getByRole('heading', { name: 'Plan a session' })).toBeFocused();
  await page.getByRole('combobox', { name: 'Session batch' }).selectOption({ label: batchName! + ' · Velocity Arena Demo' });
  await page.getByLabel('Occurrence date').fill(first);
  await page.getByRole('button', { name: 'Add occurrence date' }).click();
  await page.getByLabel('Occurrence date').fill(second);
  await page.getByRole('button', { name: 'Add occurrence date' }).click();
  await page.getByLabel('Start time').fill('17:00');
  await page.getByLabel('End time').fill('18:00');
  await page.getByRole('combobox', { name: 'Facility', exact: true }).selectOption({ label: 'Football pitch' });
  await page.getByRole('checkbox', { name: 'Anika Raval' }).check();
  const preview = page.getByRole('button', { name: 'Preview and check availability' });
  await preview.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByText('Available at preview', { exact: false })).toHaveCount(2);
  await expect(page.getByRole('button', { name: 'Save drafts' })).toBeDisabled();
  await page.getByRole('checkbox', { name: 'Confirm these occurrences' }).check();
  await page.getByRole('button', { name: 'Save drafts' }).click();
  await expect(page.getByText('Draft sessions created.')).toBeVisible();
  await page.getByLabel('Calendar date').fill(first);
  await page.getByRole('combobox', { name: 'Session status' }).selectOption('draft');
  const draftCards = page.locator('.schedule-week .schedule-card').filter({ hasText: batchName! });
  await expect(draftCards).toHaveCount(2);
  await checkWidths(page);
  await page.getByRole('button', { name: 'List view' }).click();
  await expect(page.getByRole('button', { name: 'List view' })).toHaveAttribute('aria-pressed', 'true');
  await page.locator('.schedule-cards .schedule-card').filter({ hasText: batchName! }).first()
    .getByRole('button', { name: 'First Touch Under Pressure' }).click();
  await page.getByRole('button', { name: 'Publish draft' }).click();
  await expect(page.getByText('Session published.')).toBeVisible();
  const availabilityPath = '/api/v1/venues/demo-velocity-arena/facilities/football-pitch/booking-availability/?date=' + first;
  async function isOccupied(clock: string) {
    const { slots } = await (await page.request.get(availabilityPath)).json();
    return slots.find((item: { localStartsAt: string }) => item.localStartsAt.slice(11, 16) === clock)?.occupied;
  }
  expect(await isOccupied('17:00')).toBe(true);
  await page.getByRole('button', { name: 'Edit session', exact: true }).click();
  await page.getByLabel('Start time').fill('18:00');
  await page.getByLabel('End time').fill('19:00');
  await preview.click();
  await page.getByRole('checkbox', { name: 'Confirm these occurrences' }).check();
  await page.getByRole('button', { name: 'Save session changes' }).click();
  await expect(page.getByText('Session updated.')).toBeVisible();
  expect(await isOccupied('17:00')).toBe(false);
  expect(await isOccupied('18:00')).toBe(true);
  await page.getByText('Cancel session', { exact: true }).click();
  await page.getByLabel('Cancellation reason').fill('Synthetic browser verification');
  await page.getByRole('button', { name: 'Confirm cancellation' }).click();
  await expect(page.getByText('Session cancelled.')).toBeVisible();
  expect(await isOccupied('18:00')).toBe(false);
});

test('coach sees assigned upcoming and historical sessions without staff controls', async ({ page }) => {
  test.skip(!coachEmail || !password, 'Requires a provisioned local demonstration coach account.');
  await signIn(page, coachEmail!, '/account/coaching');
  await expect(page.getByRole('heading', { name: 'Upcoming and in-progress sessions' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Session history' })).toBeVisible();
  await expect(page.locator('.schedule-card').filter({ hasText: 'Completed' }).first()).toContainText('Anika Raval');
  await expect(page.locator('.schedule-card').filter({ hasText: 'Scheduled' }).first()).toContainText('Football pitch');
  await expect(page.getByRole('button', { name: 'New sessions' })).toHaveCount(0);
  await checkWidths(page);
  expect((await page.request.get(base + 'staff/schedule/options/')).status()).toBe(403);
});
