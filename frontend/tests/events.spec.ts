import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const { SPORTSYNC_EVENTS_ID: id, SPORTSYNC_EVENTS_ADMIN: admin, SPORTSYNC_EVENTS_FIRST: first,
  SPORTSYNC_EVENTS_SECOND: second, SPORTSYNC_EVENTS_DESK: desk, SPORTSYNC_EVENTS_PASSWORD: password } = process.env;
const widths = [1920, 1440, 1280, 1024, 768, 390, 360, 320];
test.use({ actionTimeout: 12000 });

async function widthsCheck(page: Page) {
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth), { message: String(width) }).toBeLessThanOrEqual(width);
  }
}

async function signIn(page: Page, email: string, path: string) {
  await page.goto(path);
  if (path.startsWith('/events/')) await page.getByRole('link', { name: 'Sign in to register' }).click();
  await expect(page).toHaveURL(/\/login\?next=/);
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password!);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(path);
}

function localTime(offset: number) {
  const pieces = Object.fromEntries(new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(new Date(Date.now() + offset * 60_000)).map((item) => [item.type, item.value]));
  return `${pieces.year}-${pieces.month}-${pieces.day}T${pieces.hour}:${pieces.minute}`;
}

async function confirm(page: Page, label: string) {
  await page.getByRole('button', { name: label, exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('button', { name: 'Back' })).toBeFocused();
  await dialog.getByRole('button', { name: 'Confirm', exact: true }).click();
}

async function locateStaffEvent(page: Page, title: string) {
  await page.getByRole('searchbox', { name: 'Search venue events' }).fill(title);
  await page.getByRole('button', { name: 'Filter schedule' }).click();
  await page.getByRole('button', { name: title, exact: true }).click();
  await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible();
}

test('public discovery filters, keyboard navigation and appearance', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Club', exact: true }).click();
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Events', exact: true }).click();
  await page.getByRole('combobox', { name: 'Sport', exact: true }).selectOption('football');
  await page.getByRole('combobox', { name: 'Category', exact: true }).selectOption('workshop');
  await page.getByRole('searchbox', { name: 'Search events' }).fill('Small-sided');
  await page.getByRole('button', { name: 'Apply filters' }).click();
  const link = page.getByRole('link', { name: 'Small-sided football workshop', exact: true });
  await expect(link).toBeVisible();
  await expect(page.getByText(/Full.*Waitlist available/)).toBeVisible();
  await widthsCheck(page);
  await link.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Small-sided football workshop' })).toBeVisible();
  await expect(page.getByText('0 places available')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Sign in to register' })).toBeVisible();
  await widthsCheck(page);
  await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'dark' });
  for (const theme of ['dark', 'light', 'system']) {
    await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme === 'light' ? 'light' : 'dark');
    const axe = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(axe.violations.map((item) => item.id), theme).toEqual([]);
  }
});

test('staff publication and capacity, customer queue and cancellation, scoped check-in and completion', async ({ page, browser, baseURL }) => {
  test.skip(!id || !admin || !first || !second || !desk || !password, 'Requires isolated event fixtures.');
  test.setTimeout(90000);
  const contexts = await Promise.all([browser.newContext({ baseURL }), browser.newContext({ baseURL }),
    browser.newContext({ baseURL, viewport: { width: 390, height: 844 }, hasTouch: true })]);
  try {
    const athlete = await contexts[0].newPage();
    const waiting = await contexts[1].newPage();
    const reception = await contexts[2].newPage();
    const title = 'Browser event ' + id;
    await signIn(page, admin!, '/staff/events');
    await page.getByText('New event draft', { exact: true }).click();
    const form = page.locator('form').filter({ has: page.getByLabel('Event title', { exact: true }) });
    await form.getByLabel('Event title').fill(title);
    await form.getByLabel('Category').selectOption('community');
    await form.getByLabel('Facility').selectOption({ label: 'Velocity Arena Demo · Events browser ' + id });
    await form.getByRole('combobox', { name: 'Sport', exact: true }).selectOption({ label: 'Football' });
    await form.getByLabel('Organizer').fill('Synthetic venue team');
    await form.getByLabel('Participant capacity').fill('1');
    await form.getByLabel('Description').fill('Free synthetic verification session.');
    await form.getByLabel('Registration opens').fill(localTime(-60));
    await form.getByLabel('Registration closes').fill(localTime(24 * 60));
    await form.getByLabel('Event start').fill(localTime(48 * 60));
    await form.getByLabel('Event end').fill(localTime(49 * 60));
    await form.getByRole('button', { name: 'Preview availability' }).click();
    await expect(page.getByText('Facility is available for this interval.')).toBeVisible();
    await form.getByRole('button', { name: 'Create draft' }).click();
    await expect(page.getByText('Event draft saved.')).toBeVisible();
    await page.getByLabel('Event operation').selectOption('publish');
    await page.getByRole('button', { name: 'Record event operation' }).click();
    const publicLink = page.getByRole('link', { name: 'Public event detail' });
    await expect(publicLink).toBeVisible();
    const path = (await publicLink.getAttribute('href'))!;
    await form.getByRole('button', { name: 'Preview availability' }).click();
    await expect(page.getByText('Another scheduled event overlaps this event.')).toBeVisible();
    await widthsCheck(page);
    await signIn(athlete, first!, path);
    await expect(athlete.getByText('1 places available')).toBeVisible();
    await confirm(athlete, 'Register for event');
    await expect(athlete.getByText('Registration confirmed.')).toBeVisible();
    await signIn(waiting, second!, path);
    await confirm(waiting, 'Join waitlist');
    await expect(waiting.getByText('Waitlist position 1')).toBeVisible();
    await athlete.goto('/account/events');
    const owned = athlete.locator('article').filter({ has: athlete.getByRole('heading', { name: title, exact: true }) });
    await owned.getByRole('button', { name: 'Cancel registration' }).click();
    await athlete.getByRole('dialog').getByRole('button', { name: 'Confirm', exact: true }).click();
    await expect(owned.getByText('cancelled', { exact: true })).toBeVisible();
    await waiting.goto('/account/events');
    await expect(waiting.getByText(/Promoted from the waitlist/)).toBeVisible();
    await widthsCheck(waiting);
    await waiting.goto('/staff/events');
    await expect(waiting.getByRole('alert')).toContainText('does not have access');
    await signIn(reception, desk!, '/staff/events');
    await locateStaffEvent(reception, 'Browser live ' + id);
    await expect(reception.getByLabel('Event operation')).toHaveCount(0);
    await reception.getByLabel('Participant email').fill(first!);
    await reception.getByRole('button', { name: 'Find participant' }).tap();
    await reception.getByRole('button', { name: 'Confirm check-in' }).tap();
    await expect(reception.getByText('Participant checked in.')).toBeVisible();
    await locateStaffEvent(page, 'Browser historical ' + id);
    await page.getByLabel('Event operation').selectOption('complete');
    await page.getByRole('button', { name: 'Record event operation' }).click();
    await expect(page.getByText(/completed · capacity/)).toBeVisible();
    await athlete.goto('/account/progress');
    await expect(athlete.getByText('Browser historical ' + id, { exact: true })).toBeVisible();
    await locateStaffEvent(page, title);
    await page.getByLabel('Event operation').selectOption('capacity');
    await page.getByLabel('New capacity').fill('2');
    await page.getByRole('button', { name: 'Record event operation' }).click();
    await expect(page.getByText(/scheduled · capacity 2/)).toBeVisible();
    await page.getByLabel('Event operation').selectOption('cancel');
    await page.getByLabel('Cancellation reason').fill('Synthetic browser closure');
    await page.getByLabel('Confirm your password').fill(password!);
    await page.getByRole('button', { name: 'Record event operation' }).click();
    await expect(page.getByText(/cancelled · capacity/)).toBeVisible();
    await waiting.goto('/account/events');
    await expect(waiting.getByText('cancelled', { exact: true })).toBeVisible();
  } finally { await Promise.all(contexts.map((context) => context.close())); }
});
