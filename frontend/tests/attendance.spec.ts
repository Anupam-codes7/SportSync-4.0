import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const password = process.env.SPORTSYNC_ATTENDANCE_PASSWORD;
const open = process.env.SPORTSYNC_ATTENDANCE_OPEN_SESSION;
const completed = process.env.SPORTSYNC_ATTENDANCE_COMPLETED_SESSION;
const receptionist = process.env.SPORTSYNC_ATTENDANCE_RECEPTION;
const coach = process.env.SPORTSYNC_ATTENDANCE_COACH;
const admin = process.env.SPORTSYNC_ATTENDANCE_ADMIN;
const first = process.env.SPORTSYNC_ATTENDANCE_FIRST_CUSTOMER;
const widths = [1920, 1440, 1280, 1024, 768, 390, 360, 320];

async function login(page: Page, email: string, path: string) {
  await page.goto(path);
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

test('live receptionist discovers today’s venue session, verifies a manual check-in and sees duplicate status', async ({ browser, baseURL }) => {
  test.skip(!open || !receptionist || !password || !first, 'Requires the isolated live attendance fixture.');
  const touch = await browser.newContext({ baseURL, hasTouch: true, viewport: { width: 390, height: 844 } });
  try {
    const mobile = await touch.newPage();
    await login(mobile, receptionist!, '/staff/coaching/check-in');
    await expect(mobile.getByRole('heading', { name: 'Today’s sessions' })).toBeVisible();
    await mobile.getByRole('combobox', { name: 'Venue', exact: true }).selectOption('demo-velocity-arena');
    await mobile.locator('.schedule-card').filter({ hasText: 'Browser live check-in' }).getByRole('link', { name: 'Open check-in' }).tap();
    await expect(mobile).toHaveURL(new RegExp(open!));
    await mobile.getByRole('combobox', { name: 'Lookup method' }).selectOption('token');
    await mobile.getByLabel('Athlete Pass verification code', { exact: true }).fill('invalid-verification');
    await mobile.getByRole('button', { name: 'Find confirmed participant' }).tap();
    await expect(mobile.getByRole('alert')).toContainText('Athlete Pass could not be verified');
    await mobile.getByRole('combobox', { name: 'Lookup method' }).selectOption('email');
    await mobile.getByLabel('Customer email').fill(first!);
    const find = mobile.getByRole('button', { name: 'Find confirmed participant' });
    await find.focus();
    await mobile.keyboard.press('Enter');
    await expect(mobile.getByText('Confirmed enrolment · Email matched')).toBeVisible();
    await mobile.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'dark' });
    await mobile.getByRole('button', { name: 'Check in', exact: true }).tap();
    const feedback = mobile.getByText('Check-in recorded as present.', { exact: true });
    await expect(feedback).toBeVisible();
    await expect(feedback).toHaveCSS('animation-name', 'none');
    await find.tap();
    await expect(mobile.getByText('Attendance already recorded.')).toBeVisible();
    await expect(mobile.getByRole('button', { name: 'Check in', exact: true })).toHaveCount(0);
    await checkWidths(mobile);
    for (const theme of ['dark', 'light', 'system']) {
      await mobile.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
      await expect(mobile.locator('html')).toHaveAttribute('data-theme', theme === 'light' ? 'light' : 'dark');
      const audit = await new AxeBuilder({ page: mobile }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
      expect(audit.violations.map((item) => ({ id: item.id, targets: item.nodes.map((node) => node.target) })), theme).toEqual([]);
    }
    await mobile.emulateMedia({ colorScheme: 'light' });
    await expect(mobile.locator('html')).toHaveAttribute('data-theme', 'light');
  } finally {
    await touch.close();
  }
});

test('live assigned coach records an attendee from the scoped roster', async ({ page }) => {
  test.skip(!coach || !open || !password, 'Requires a local assigned coach.');
  await login(page, coach!, '/account/coaching');
  await page.getByRole('link', { name: 'My attendance rosters' }).click();
  await page.getByRole('link', { name: 'Open attendance roster' })
    .and(page.locator(`[href="/account/coaching/attendance/${open}"]`)).click();
  await page.getByRole('button', { name: 'Mark Roster Athlete present' }).click();
  await expect(page.getByText('Attendance recorded for 1 participant.')).toBeVisible();
  const row = page.getByRole('row', { name: /Roster Athlete/ });
  await expect(row).toContainText('Present');
  await expect(row).toContainText('venue time');
  await expect(page.getByRole('button', { name: 'Finalize attendance' })).toHaveCount(0);
  await checkWidths(page);
});

test('live venue admin corrects with fresh proof and explicitly finalizes an unmarked completed roster', async ({ page }) => {
  test.skip(!admin || !open || !completed || !password, 'Requires a venue administrator and attendance fixtures.');
  test.setTimeout(60_000);
  await login(page, admin!, '/staff/coaching/attendance/' + open);
  const row = page.getByRole('row', { name: /Checkin Athlete/ });
  const initial = await row.locator('.attendance-decision time').getAttribute('dateTime');
  await page.getByRole('button', { name: 'Correct Checkin Athlete' }).click();
  const correction = page.getByRole('dialog', { name: 'Correct attendance for Checkin Athlete' });
  await expect(correction.getByRole('button', { name: 'Back' })).toBeFocused();
  await correction.getByRole('combobox', { name: 'New attendance status' }).selectOption('late');
  await correction.getByLabel('Correction reason').fill('Synthetic verified late arrival');
  await correction.getByLabel('Confirm your password').fill(password!);
  await correction.getByRole('button', { name: 'Confirm', exact: true }).click();
  await expect(page.getByText('Attendance correction recorded.')).toBeVisible();
  await expect(row.locator('.attendance-decision time')).toHaveAttribute('dateTime', initial!);
  await row.getByText('Audit history', { exact: true }).click();
  await expect(row).toContainText('Present → Late');
  await expect(row).toContainText('Synthetic verified late arrival');
  await page.goto('/staff/coaching/attendance/' + completed);
  await page.getByRole('button', { name: 'Finalize attendance' }).click();
  const final = page.getByRole('dialog', { name: 'Finalize attendance' });
  await expect(final.getByText('1 unmarked participant requires an explicit disposition.')).toBeVisible();
  await final.getByRole('combobox', { name: 'Unmarked disposition' }).selectOption('excused');
  await final.getByLabel('Disposition reason').fill('Synthetic historical excused disposition');
  await final.getByLabel('Confirm your password').fill(password!);
  await final.getByRole('button', { name: 'Confirm', exact: true }).click();
  await expect(page.getByText('Attendance finalized.', { exact: true })).toBeVisible();
  const historical = page.getByRole('row', { name: /Historical Athlete/ });
  await expect(historical).toContainText('Excused');
  await page.getByRole('button', { name: 'Correct Historical Athlete' }).click();
  const amendment = page.getByRole('dialog', { name: 'Correct attendance for Historical Athlete' });
  await expect(amendment.getByText(/amends finalized attendance/)).toBeVisible();
  await amendment.getByRole('combobox', { name: 'New attendance status' }).selectOption('absent');
  await amendment.getByLabel('Correction reason').fill('Synthetic finalized attendance amendment');
  await amendment.getByLabel('Confirm your password').fill(password!);
  await amendment.getByRole('button', { name: 'Confirm', exact: true }).click();
  await expect(historical).toContainText('Absent');
  await historical.getByText('Audit history', { exact: true }).click();
  await expect(historical).toContainText('Synthetic historical excused disposition');
  await expect(historical).toContainText('Synthetic finalized attendance amendment');
});

test('live customer sees only their attendance and the original venue-local check-in', async ({ page }) => {
  test.skip(!first || !password || !open, 'Requires a verified customer fixture.');
  await login(page, first!, '/account/training');
  await page.getByRole('link', { name: 'Attendance history' }).click();
  await expect(page.getByRole('heading', { name: 'Attendance history' })).toBeVisible();
  const card = page.locator('.schedule-card').filter({ hasText: 'Browser live check-in' });
  await expect(card).toContainText('Late');
  await expect(card.locator('.attendance-decision time')).toContainText('venue time');
  await expect(page.getByText('Roster Athlete', { exact: true })).toHaveCount(0);
  await expect(page.getByText('Synthetic verified late arrival')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Check in', exact: true })).toHaveCount(0);
  await checkWidths(page);
});
