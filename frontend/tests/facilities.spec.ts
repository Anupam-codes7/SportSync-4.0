import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import fixture from '../../docs/fixtures/facility-api.json' with { type: 'json' };
import { localToday, shiftDay } from '../src/facilities/dates';

const venue = '/venues/demo-velocity-arena';
const court = venue + '/facilities/badminton-court';
const scopedFacilities = '/facilities?venue=demo-velocity-arena';

test('published facilities drive the navigator, gallery, search, filters and venue links', async ({ page }) => {
  const response = await page.request.get('/api/v1/facilities/?venue=demo-velocity-arena');
  expect(response.ok()).toBe(true);
  const { count } = await response.json() as typeof fixture.facilityList;
  await page.goto(scopedFacilities);
  const tabs = page.getByRole('tablist', { name: 'Select a facility' });
  const panel = page.getByRole('tabpanel');
  await expect(tabs.getByRole('tab')).toHaveCount(8);
  await expect(page.getByText(`${count} facilities`, { exact: true })).toBeVisible();
  await expect(panel.getByRole('heading', { name: 'Archery range' })).toBeVisible();
  await tabs.getByRole('tab', { name: /Athletics track/ }).click();
  await expect(panel.getByRole('heading', { name: 'Athletics track' })).toBeVisible();
  await tabs.getByRole('tab', { name: /Athletics track/ }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(tabs.getByRole('tab', { name: /Badminton court/ })).toHaveAttribute('aria-selected', 'true');
  await expect(panel.getByRole('heading', { name: 'Badminton court' })).toBeVisible();
  await expect(panel.getByRole('link', { name: 'View facility' })).toHaveAttribute('href', court);
  await expect(panel.getByText('4 people')).toBeVisible();
  await expect(panel.getByText('Illustrative sports photography')).toBeVisible();
  await page.goBack();
  await expect(panel.getByRole('heading', { name: 'Athletics track' })).toBeVisible();
  await page.getByRole('button', { name: 'Next page' }).click();
  await tabs.getByRole('tab', { name: /Swimming pool/ }).click();
  await expect(panel.getByRole('heading', { name: 'Swimming pool' })).toBeVisible();
  await expect(panel.getByRole('link', { name: 'Check availability' })).toHaveAttribute('href', /swimming-pool#availability$/);
  await page.getByRole('button', { name: 'Previous page' }).click();

  const gallery = page.getByRole('region', { name: 'Facility gallery' });
  await gallery.getByRole('button', { name: 'Next gallery image' }).click();
  await expect(gallery.getByRole('heading', { name: 'Athletics track' })).toBeVisible();
  await expect(gallery.getByRole('link', { name: 'Explore facility' })).toHaveCount(1);
  const stage = gallery.getByRole('group', { name: 'Gallery slides' });
  await stage.focus();
  await page.keyboard.press('ArrowRight');
  await expect(gallery.getByRole('heading', { name: 'Badminton court' })).toBeVisible();
  await stage.scrollIntoViewIfNeeded();
  const bounds = (await stage.boundingBox())!;
  const x = bounds.x + bounds.width * .5;
  const y = bounds.y + 65;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + 85, y, { steps: 4 });
  await page.mouse.up();
  await expect(gallery.getByRole('heading', { name: 'Athletics track' })).toBeVisible();

  await page.getByRole('combobox', { name: 'Venue', exact: true }).selectOption('demo-velocity-arena');
  await page.getByRole('combobox', { name: 'Sport', exact: true }).selectOption('badminton');
  await page.getByRole('combobox', { name: 'Facility type' }).selectOption('court');
  await expect(tabs.getByRole('tab')).toHaveCount(1);
  await page.getByLabel('Search facilities').fill('equipment storage');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(page).toHaveURL(/q=equipment\+storage/);
  await expect(panel.getByRole('heading', { name: 'Badminton court' })).toBeVisible();
  await page.getByLabel('Search facilities').fill('no-matching-amenity');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'No facilities found' })).toBeVisible();

  await page.getByRole('link', { name: 'Browse venues' }).click();
  await page.locator(`a[href="${venue}"]`).filter({ hasText: 'View venue' }).click();
  await expect(page).toHaveURL(new RegExp(venue + '$'));
  await page.getByRole('link', { name: 'Badminton court' }).click();
  await expect(page.getByRole('heading', { name: 'Badminton court', level: 1 })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Explore availability' })).toBeVisible();
  const today = localToday('Asia/Kolkata');
  let checked = false;
  for (let days = 1; days <= 7; days += 1) {
    const day = shiftDay(today, days);
    const live = await page.request.get('/api/v1' + court + '/booking-availability/?date=' + day);
    const schedule = await live.json();
    if (schedule.status !== 'available') continue;
    await page.getByLabel('Venue-local date').fill(day);
    await expect(page.locator('.facility-slots li')).toHaveCount(schedule.slots.length);
    await expect(page.getByRole('link', { name: 'Book this facility' })).toHaveAttribute('href', court + '/book?date=' + day);
    checked = true;
    break;
  }
  expect(checked).toBe(true);
  await page.goto('/sports/badminton');
  await page.getByRole('link', { name: 'Find badminton facilities' }).click();
  await expect(page).toHaveURL(/sport=badminton/);
  await page.getByRole('combobox', { name: 'Venue', exact: true }).selectOption('demo-velocity-arena');
  await expect(panel.getByRole('heading', { name: 'Badminton court' })).toBeVisible();
});

test('mobile gallery accepts a horizontal touch swipe', async ({ page, context }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(scopedFacilities);
  const gallery = page.getByRole('region', { name: 'Facility gallery' });
  await expect(gallery.getByRole('heading', { name: 'Archery range' })).toBeVisible();
  const stage = gallery.getByRole('group', { name: 'Gallery slides' });
  await stage.scrollIntoViewIfNeeded();
  const bounds = (await stage.boundingBox())!;
  const x = Math.round(bounds.x + bounds.width * .7);
  const y = Math.round(bounds.y + bounds.height * .3);
  const device = await context.newCDPSession(page);
  await device.send('Emulation.setTouchEmulationEnabled', { enabled: true });
  await device.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
  await device.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: x - 96, y }] });
  await device.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await expect(gallery.getByRole('heading', { name: 'Athletics track' })).toBeVisible();
});

test('availability handles an expired date, stale response, closure, error and recovery', async ({ page }) => {
  const today = localToday('Asia/Kolkata');
  const tomorrow = shiftDay(today, 1);
  const later = shiftDay(today, 2);
  let release = () => {};
  const delayed = new Promise<void>((resolve) => { release = resolve; });
  let failed = false;
  await page.route('**/booking-availability/?date=*', async (route) => {
    const date = new URL(route.request().url()).searchParams.get('date')!;
    const booking = { ...fixture.available, mode: 'reservation_aware', date, bookableCount: 0 };
    if (date === tomorrow) {
      await delayed;
      return route.fulfill({ json: { ...booking, slots: [] } }).catch(() => {});
    }
    if (date === later && !failed) {
      failed = true;
      return route.fulfill({ status: 503, json: { detail: 'Unavailable' } });
    }
    return route.fulfill({ json: { ...booking, status: date === later ? 'closed' : 'no_slots', slots: [] } });
  });
  await page.goto(court + '?date=2000-01-01#availability');
  await expect(page.getByText('That date has passed.', { exact: false })).toBeVisible();
  await expect(page.getByText('No eligible slots remain', { exact: false })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Previous date' })).toBeDisabled();
  await expect(page.locator('#availability')).toBeFocused();
  const firstRequest = page.waitForRequest((request) => request.url().endsWith('date=' + tomorrow));
  await page.getByRole('button', { name: 'Next date' }).click();
  await firstRequest;
  await page.getByRole('button', { name: 'Next date' }).click();
  await expect(page.getByRole('alert')).toContainText('temporarily unavailable');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByText('This facility is closed on the selected date.')).toBeVisible();
  release();
  await expect(page.getByLabel('Venue-local date')).toHaveValue(later);
  await expect(page.getByText('schedule-eligible slots')).toHaveCount(0);
  await page.goto('/venues/demo-velocity-arena/facilities/no-such-facility');
  await expect(page.getByRole('heading', { name: 'Facility unavailable' })).toBeVisible();
});

test('facility routes respect reduced motion, themes and the eight responsive widths', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  for (const route of ['/facilities', court, '/venues', venue]) {
    await page.goto(route);
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    for (const theme of ['dark', 'light']) {
      await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
      for (const width of [320, 360, 390, 768, 1024, 1280, 1440, 1920]) {
        await page.setViewportSize({ width, height: 850 });
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      }
      if (route === '/facilities' || route === court) {
        await page.setViewportSize({ width: 390, height: 850 });
        const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
        expect(result.violations).toEqual([]);
      }
    }
  }
});

test('an unsupported venue zone leaves facility details available and disables schedule exploration', async ({ page }) => {
  await page.route('**/api/v1' + court + '/', (route) => route.fulfill({
    json: { ...fixture.facilityList.facilities[0], timeZone: 'Unavailable/Zone' },
  }));
  const scheduleRequests: string[] = [];
  page.on('request', (request) => {
    if (request.url().includes('/booking-availability/?')) scheduleRequests.push(request.url());
  });
  await page.goto(court + '#availability');
  await expect(page.getByRole('heading', { name: 'Badminton court', level: 1 })).toBeVisible();
  await expect(page.getByRole('alert')).toHaveText('The venue’s time zone is unavailable. The schedule cannot be displayed.');
  await expect(page.locator('#availability')).toBeFocused();
  await expect(page.getByLabel('Venue-local date')).toHaveCount(0);
  expect(scheduleRequests).toEqual([]);
});
