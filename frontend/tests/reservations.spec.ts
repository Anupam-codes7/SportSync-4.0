import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import identity from '../../docs/fixtures/identity-api.json' with { type: 'json' };
import fixture from '../../docs/fixtures/reservation-api.json' with { type: 'json' };
import { localToday, shiftDay } from '../src/facilities/dates';

const court = '/venues/demo-velocity-arena/facilities/badminton-court';
const day = () => shiftDay(localToday('Asia/Kolkata'), 3);
const booking = (date = day()) => court + '/book?date=' + date;
const list = '/account?section=reservations';
const api = '/api/v1/reservations/';
const reference = fixture.confirmation.reference;
const detail = '/account/reservations/' + reference;
const detailApi = api + reference + '/';

function substitute<T>(value: T, date: string): T {
  return JSON.parse(JSON.stringify(value).replaceAll('2027-01-04', date));
}

const confirmation = () => ({
  ...substitute(fixture.confirmation, day()),
  venue: { slug: 'demo-velocity-arena', name: 'Demo Velocity Arena' },
  facility: { slug: 'badminton-court', name: 'Badminton court' },
});

async function session(page: Page, initial = true) {
  let signedIn = initial;
  await page.route('**/api/v1/auth/**', (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/login/')) signedIn = true;
    const user = signedIn ? identity.customerSession.user : null;
    return route.fulfill({ json: path.endsWith('/profile/') ? { user } : { ...identity.customerSession, user, googleClientId: null } });
  });
  return (value: boolean) => { signedIn = value; };
}

async function availability(page: Page, occupied = () => false) {
  await page.route('**/booking-availability/?date=*', (route) => {
    const date = new URL(route.request().url()).searchParams.get('date')!;
    const value = substitute(fixture.bookingAvailability, date);
    return route.fulfill({ json: {
      ...value, venueSlug: confirmation().venue.slug, facilitySlug: confirmation().facility.slug,
      bookableCount: occupied() ? 1 : 2,
      slots: [{ ...value.slots[0], occupied: occupied(), bookable: !occupied() }, value.slots[1]],
    } });
  });
}

async function review(page: Page) {
  await page.getByRole('group', { name: 'Time slots' }).getByRole('button', { name: /08:00.*Available/ }).click();
  await page.getByRole('button', { name: 'Review reservation' }).click();
  await expect(page.getByRole('heading', { name: 'Review reservation' })).toBeFocused();
}

test('signed-out booking keeps the venue-local date through sign-in and requires a new explicit review', async ({ page }) => {
  await session(page, false);
  await availability(page);
  const posts: string[] = [];
  page.on('request', (request) => { if (request.method() === 'POST' && request.url().includes(api)) posts.push(request.url()); });
  await page.goto(court + '?date=' + day() + '#availability');
  await page.getByRole('link', { name: 'Book this facility' }).click();
  await expect(page.getByLabel('Venue-local date')).toHaveValue(day());
  await page.getByRole('link', { name: 'Sign in to book' }).click();
  expect(new URL(page.url()).searchParams.get('next')).toBe(booking());
  await page.getByLabel('Email address').fill('fixture@example.test');
  await page.getByLabel('Password', { exact: true }).fill('fixture-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByLabel('Venue-local date')).toHaveValue(day());
  await expect(page.getByRole('button', { name: 'Review reservation' })).toBeDisabled();
  expect(posts).toEqual([]);
});

test('a busy slot refreshes availability and restores selection focus without losing the date', async ({ page }) => {
  await session(page);
  let occupied = false;
  await availability(page, () => occupied);
  await page.route('**' + api, (route) => {
    occupied = true;
    return route.fulfill({ status: 409, json: fixture.slotOccupied });
  });
  await page.goto(booking());
  await review(page);
  await page.getByRole('button', { name: 'Confirm reservation' }).click();
  await expect(page.getByRole('alert')).toContainText(fixture.slotOccupied.message);
  await expect(page.getByRole('heading', { name: 'Choose a time' })).toBeFocused();
  await expect(page.getByRole('button', { name: /08:00.*Occupied/ })).toBeDisabled();
  await expect(page.getByRole('button', { name: /08:30.*Available/ })).toBeEnabled();
  await expect(page.getByLabel('Venue-local date')).toHaveValue(day());
  await expect(page.locator('.receipt-paper')).toHaveCount(0);
});

test('a confirmed event conflict clears the rejected booking and restores time selection', async ({ page }) => {
  await session(page);
  await availability(page, () => false);
  const message = 'A confirmed event overlaps this time.';
  await page.route('**' + api, (route) => route.fulfill({ status: 409, json: { code: 'event_conflict', message } }));
  await page.goto(booking());
  await review(page);
  await page.getByRole('button', { name: 'Confirm reservation' }).click();
  await expect(page.getByRole('alert')).toContainText(message);
  await expect(page.getByRole('heading', { name: 'Choose a time' })).toBeFocused();
  await expect(page.getByRole('button', { name: 'Review reservation' })).toBeDisabled();
  await expect(page.getByLabel('Venue-local date')).toHaveValue(day());
});

test('calendar bounds and closed days are visible, and rate limiting preserves the selected intent', async ({ page }) => {
  await session(page);
  await availability(page);
  const today = localToday('Asia/Kolkata');
  const last = shiftDay(today, 30);
  await page.route('**/booking-availability/?date=' + last, (route) => route.fulfill({ json: {
    ...substitute(fixture.bookingAvailability, last), status: 'closed', bookableCount: 0, slots: [], effectiveHours: [],
  } }));
  await page.route('**' + api, (route) => route.fulfill({ status: 429, headers: { 'Retry-After': '10' }, json: {
    code: 'rate_limited', message: 'Too many requests.',
  } }));
  await page.goto(booking(last));
  const input = page.getByLabel('Venue-local date');
  await expect(input).toHaveAttribute('min', today);
  await expect(input).toHaveAttribute('max', last);
  await expect(page.getByRole('button', { name: 'Next date' })).toBeDisabled();
  await expect(page.getByText('This facility is closed on the selected date.')).toBeVisible();
  await input.fill(day());
  await review(page);
  await page.getByRole('button', { name: 'Confirm reservation' }).click();
  await expect(page.getByRole('alert')).toHaveText('Too many requests. Try again in 10 seconds.');
  await expect(page.getByRole('button', { name: 'Confirm reservation' })).toBeEnabled();
  await expect(page.getByRole('button', { name: /08:00.*Available/ })).toHaveAttribute('aria-pressed', 'true');
});

test('an uncertain create persists the same payload and key across reload and retries only on request', async ({ page }) => {
  await session(page);
  await availability(page);
  let release = () => {};
  const gate = new Promise<void>((resolve) => { release = resolve; });
  const requests: { key: string; body: unknown }[] = [];
  await page.route('**' + detailApi, (route) => route.fulfill({ json: confirmation() }));
  await page.route('**' + api, async (route) => {
    const request = route.request();
    expect(request.headers()['x-csrftoken']).toBe(identity.customerSession.csrfToken);
    requests.push({ key: request.headers()['idempotency-key'], body: request.postDataJSON() });
    if (requests.length === 1) {
      await gate;
      return route.abort();
    }
    return route.fulfill({ json: confirmation(), headers: { 'Idempotent-Replay': 'true' } });
  });
  await page.goto(booking());
  await review(page);
  await page.getByRole('button', { name: 'Confirm reservation' }).evaluate((button: HTMLButtonElement) => {
    button.click();
    button.click();
  });
  await expect(page.getByRole('button', { name: 'Confirming…' })).toBeDisabled();
  release();
  await expect(page.getByRole('alert')).toContainText('We couldn’t confirm the outcome.');
  await expect(page.locator('.receipt-paper')).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole('button', { name: 'Retry same request' })).toBeEnabled();
  expect(requests).toHaveLength(1);
  await page.getByRole('button', { name: 'Retry same request' }).click();
  await expect(page.getByRole('heading', { name: 'Reservation confirmed' })).toBeFocused();
  await expect(page.locator('.receipt-paper')).toContainText(reference);
  await expect(page.locator('.receipt-paper')).toHaveCSS('animation-name', 'none');
  expect(requests).toHaveLength(2);
  expect(requests[0]).toEqual(requests[1]);
  expect(requests[0].key).toMatch(/^[0-9a-f-]{36}$/);
  expect(requests[0].body).toEqual({ venueSlug: 'demo-velocity-arena', facilitySlug: 'badminton-court', startsAt: confirmation().startsAt });
});

test('confirmed booking prints genuine data immediately and suppresses motion when requested', async ({ page }) => {
  await session(page);
  await availability(page);
  await page.route('**' + api, (route) => route.fulfill({ status: 201, json: confirmation() }));
  await page.goto(booking());
  const first = page.getByRole('button', { name: /08:00.*Available/ });
  await first.focus();
  await first.press('Space');
  await expect(first).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('button', { name: 'Review reservation' }).click();
  await page.getByRole('button', { name: 'Confirm reservation' }).click();
  const paper = page.getByRole('article', { name: 'Print-ready confirmation' });
  await expect(paper).toContainText(reference);
  await expect(paper).toHaveCSS('animation-name', 'receipt-emerge');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(paper).toHaveCSS('animation-name', 'none');
  await page.emulateMedia({ media: 'print' });
  await expect(page.locator('.receipt-printer')).toBeHidden();
  await expect(page.getByRole('button', { name: 'Print confirmation' })).toBeHidden();
  await expect(paper).toBeVisible();
  await expect(paper).toContainText('No payment collected');
});

test('refreshing a successful booking reopens its current owner-scoped record without reprinting', async ({ page }) => {
  await session(page);
  await availability(page);
  let posts = 0;
  await page.route('**' + api, (route) => {
    posts += 1;
    return route.fulfill({ status: 201, json: confirmation() });
  });
  const { cancelledAt, cancellationReason } = substitute(fixture.cancelled, day());
  await page.route('**' + detailApi, (route) => route.fulfill({ json: {
    ...confirmation(), status: 'cancelled', cancelledAt, cancellationReason,
  } }));
  await page.goto(booking(shiftDay(day(), 1)));
  await page.getByLabel('Venue-local date').fill(day());
  await page.goBack();
  await expect(page.getByLabel('Venue-local date')).toHaveValue(shiftDay(day(), 1));
  await page.goForward();
  await expect(page.getByLabel('Venue-local date')).toHaveValue(day());
  await review(page);
  await page.getByRole('button', { name: 'Confirm reservation' }).click();
  await expect(page.getByRole('heading', { name: 'Reservation confirmed' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('article', { name: 'Reservation record' })).toContainText(reference);
  await expect(page.locator('.receipt-paper')).toHaveCSS('animation-name', 'none');
  expect(posts).toBe(1);
});

test('booking session expiry returns to explicit selection without a confirmation or automatic post', async ({ page }) => {
  const signedIn = await session(page);
  await availability(page);
  let posts = 0;
  await page.route('**' + api, async (route) => {
    posts += 1;
    signedIn(false);
    await route.fulfill({ status: 401, json: { code: 'authentication_required', message: 'Sign in to continue.' } });
  });
  await page.goto(booking());
  await review(page);
  await page.getByRole('button', { name: 'Confirm reservation' }).click();
  await page.getByRole('link', { name: 'Sign in to book' }).click();
  await page.getByLabel('Email address').fill('fixture@example.test');
  await page.getByLabel('Password', { exact: true }).fill('fixture-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByLabel('Venue-local date')).toHaveValue(day());
  await expect(page.getByRole('button', { name: 'Review reservation' })).toBeDisabled();
  await expect(page.locator('.receipt-paper')).toHaveCount(0);
  expect(posts).toBe(1);
});

test('history handles failures, filters and pagination, and exposes only authorized detail', async ({ page }) => {
  await session(page);
  let unavailable = true;
  await page.route('**' + api + '?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    if (unavailable) return route.fulfill({ status: 503, json: { code: 'identity_unavailable', message: 'History unavailable.' } });
    const first = params.get('offset') === '0';
    return route.fulfill({ json: {
      reservations: first && params.get('status') !== 'cancelled' ? [confirmation()] : [],
      count: 1, previousOffset: first ? null : 0, nextOffset: first && !params.has('status') ? 6 : null,
    } });
  });
  await page.route('**' + detailApi, (route) => route.fulfill({ status: 404, json: {
    code: 'reservation_not_found', message: 'Reservation unavailable.',
  } }));
  await page.goto(list);
  await expect(page.getByRole('alert')).toContainText('History unavailable.');
  unavailable = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('heading', { name: 'Upcoming reservations' })).toBeVisible();
  await page.getByRole('button', { name: 'Next page' }).click();
  await expect(page.getByText('No reservations on this page.')).toBeVisible();
  await page.getByRole('button', { name: 'Previous page' }).click();
  await page.getByLabel('Status').selectOption('cancelled');
  await expect(page.getByText('No cancelled reservations yet.')).toBeVisible();
  await page.getByLabel('Status').selectOption('');
  await page.getByRole('link', { name: 'View reservation' }).click();
  await expect(page.getByRole('alert')).toHaveText('Reservation unavailable.');
  await expect(page.locator('.receipt-paper')).toHaveCount(0);
});

test('cancellation dialog manages focus and honors a server cutoff after an uncertain retry', async ({ page }) => {
  await session(page);
  await page.route('**' + detailApi, (route) => route.fulfill({ json: confirmation() }));
  const requests: { key: string; body: unknown }[] = [];
  await page.route('**' + detailApi + 'cancel/', (route) => {
    requests.push({ key: route.request().headers()['idempotency-key'], body: route.request().postDataJSON() });
    if (requests.length === 1) return route.abort();
    return route.fulfill({ status: 409, json: { code: 'cancellation_cutoff', message: 'The customer cancellation cutoff has passed.' } });
  });
  await page.goto(detail);
  const trigger = page.getByRole('button', { name: 'Cancel reservation' });
  await trigger.click();
  const dialog = page.getByRole('dialog', { name: 'Cancel this reservation?' });
  await expect(dialog.getByRole('button', { name: 'Keep reservation' })).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(trigger).toBeFocused();
  await trigger.press('Enter');
  await dialog.getByLabel('Reason (optional)').fill('Travel');
  await dialog.getByRole('button', { name: 'Confirm cancellation' }).click();
  await expect(dialog.getByRole('alert')).toContainText('We couldn’t confirm the cancellation.');
  await expect(dialog.getByLabel('Reason (optional)')).toBeDisabled();
  await dialog.getByRole('button', { name: 'Retry same cancellation' }).click();
  await expect(dialog.getByRole('alert')).toContainText('The customer cancellation cutoff has passed.');
  expect(requests[1]).toEqual(requests[0]);
  await expect(dialog.getByRole('button', { name: 'Confirm cancellation' })).toBeDisabled();
  await dialog.getByRole('button', { name: 'Close dialog' }).click();
  await expect(page.getByText('The customer cancellation deadline has passed.')).toBeVisible();
});

test('booking, receipt and history fit all eight widths and pass sampled theme accessibility checks', async ({ page }) => {
  await session(page);
  await availability(page);
  await page.route('**' + detailApi, (route) => route.fulfill({ json: confirmation() }));
  await page.route('**' + api + '?*', (route) => route.fulfill({
    json: { reservations: [confirmation()], count: 1, previousOffset: null, nextOffset: null },
  }));
  for (const route of [booking(), detail, list]) {
    await page.goto(route);
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    if (route === detail) await expect(page.locator('.receipt-paper')).toBeVisible();
    if (route === list) await expect(page.locator('.reservation-card')).toBeVisible();
    for (const theme of ['dark', 'light', 'system']) {
      await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
      for (const width of [320, 360, 390, 768, 1024, 1280, 1440, 1920]) {
        await page.setViewportSize({ width, height: 845 });
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      }
      if (theme === 'system') continue;
      await page.setViewportSize({ width: 390, height: 845 });
      const scan = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
      expect(scan.violations).toEqual([]);
    }
  }
});

test('local Django/MySQL browser journey books, lists, scopes and cancels synthetic inventory', async ({ page, browser }) => {
  const file = process.env.SPORTSYNC_RESERVATION_TEST_ACCOUNTS;
  test.skip(!file, 'Enable only with isolated synthetic development accounts.');
  const resource = process.env.SPORTSYNC_RESERVATION_TEST_FACILITY ?? court;
  const accounts = JSON.parse(readFileSync(file!, 'utf8')) as { email: string; password: string }[];
  async function login(target: Page, account: { email: string; password: string }) {
    await target.getByLabel('Email address').fill(account.email);
    await target.getByLabel('Password', { exact: true }).fill(account.password);
    await target.getByRole('button', { name: 'Sign in', exact: true }).click();
  }
  let chosenDay = '';
  let start = '';
  for (let ahead = 2; ahead < 9 && !start; ahead += 1) {
    const date = shiftDay(localToday('Asia/Kolkata'), ahead);
    const response = await page.request.get('/api/v1' + resource + '/booking-availability/?date=' + date);
    expect(response.ok()).toBe(true);
    const data = await response.json() as typeof fixture.bookingAvailability;
    const first = data.slots.find((slot) => slot.bookable);
    if (first) {
      start = first.startsAt;
      chosenDay = date;
    }
  }
  expect(start).toBeTruthy();
  await page.goto(resource + '/book?date=' + chosenDay);
  await page.getByRole('link', { name: 'Sign in to book' }).click();
  await login(page, accounts[0]);
  await expect(page.getByLabel('Venue-local date')).toHaveValue(chosenDay);
  await page.getByRole('group', { name: 'Time slots' }).getByRole('button', { name: /Available/ }).first().click();
  await page.getByRole('button', { name: 'Review reservation' }).click();
  const posted = page.waitForResponse((response) => response.request().method() === 'POST' && new URL(response.url()).pathname === api);
  await page.getByRole('button', { name: 'Confirm reservation' }).click();
  const result = await posted;
  expect(result.status()).toBe(201);
  const committed = await result.json() as typeof fixture.confirmation;
  expect(committed.startsAt).toBe(start);
  const confirmedPaper = page.getByRole('article', { name: 'Print-ready confirmation' });
  await expect(confirmedPaper).toContainText(committed.reference);
  const status = async () => {
    const response = await page.request.get('/api/v1' + resource + '/booking-availability/?date=' + chosenDay);
    return (await response.json() as typeof fixture.bookingAvailability).slots.find((slot) => slot.startsAt === start)?.occupied;
  };
  expect(await status()).toBe(true);
  await page.getByRole('link', { name: 'My reservations' }).click();
  await expect(page.getByRole('heading', { name: 'Upcoming reservations' })).toBeVisible();
  await page.locator('.reservation-card').filter({ hasText: committed.reference }).getByRole('link', { name: 'View reservation' }).click();
  await expect(confirmedPaper).toContainText(committed.reference);

  const other = await browser.newContext({ baseURL: new URL(page.url()).origin });
  try {
    const stranger = await other.newPage();
    await stranger.goto('/account/reservations/' + committed.reference);
    await stranger.getByRole('link', { name: 'Sign in to view reservation' }).click();
    await login(stranger, accounts[1]);
    await expect(stranger.getByRole('alert')).toContainText('Reservation unavailable.');
    await expect(stranger.locator('.receipt-paper')).toHaveCount(0);
  } finally {
    await other.close();
  }
  await page.getByRole('button', { name: 'Cancel reservation' }).click();
  await page.getByLabel('Reason (optional)').fill('Synthetic browser verification');
  await page.getByRole('button', { name: 'Confirm cancellation' }).click();
  await expect(page.getByRole('heading', { name: 'Reservation cancelled' })).toBeFocused();
  expect(await status()).toBe(false);
  await page.getByRole('link', { name: 'Back to My reservations' }).click();
  await expect(page.getByRole('heading', { name: 'Cancelled reservations' })).toBeVisible();
  await expect(page.getByText(committed.reference)).toBeVisible();
});
