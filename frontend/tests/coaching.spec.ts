import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const coachName = 'Anika Raval';
const widths = [1920, 1440, 1280, 1024, 768, 390, 360, 320];
const adminEmail = process.env.SPORTSYNC_COACHING_BROWSER_ADMIN;
const coachEmail = process.env.SPORTSYNC_COACHING_BROWSER_COACH;
const candidate = process.env.SPORTSYNC_COACHING_BROWSER_CANDIDATE;
const password = process.env.SPORTSYNC_COACHING_BROWSER_PASSWORD;

async function checkWidths(page: Page) {
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `${page.url()} at ${width}`).toBeLessThanOrEqual(width);
  }
}

async function signIn(page: Page, email: string, next: string) {
  await page.goto(next);
  await expect(page).toHaveURL(/\/login\?next=/);
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password!);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(next);
}

test('live directory filters coaches and opens the published profile and training programme', async ({ page, request }) => {
  const catalogue = await (await request.get('/api/v1/coaching/coaches/')).json();
  await page.goto('/sports');
  await page.getByRole('button', { name: 'Train', exact: true }).click();
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Coaches' }).click();
  await expect(page.getByRole('heading', { name: 'Find your coach' })).toBeVisible();
  await expect(page.locator('.coach-card')).toHaveCount(catalogue.results.length);
  await page.getByRole('searchbox').fill('anika');
  await page.getByRole('combobox', { name: 'Sport', exact: true }).selectOption('football');
  await page.getByRole('combobox', { name: 'Venue', exact: true }).selectOption('demo-velocity-arena');
  await page.getByRole('button', { name: 'Apply filters' }).click();
  await expect(page.locator('.coach-card')).toHaveCount(1);
  await page.getByRole('link', { name: 'View profile' }).click();
  await expect(page.getByRole('heading', { name: coachName })).toBeVisible();
  await expect(page.getByText('Synthetic qualifications for demonstration.')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Athletics' })).toBeVisible();
  await page.getByRole('link', { name: 'Explore programmes' }).click();
  await expect(page.locator('.programme-card')).toHaveCount(1);
  await expect(page.getByRole('combobox', { name: 'Coach', exact: true }).locator('option:checked')).toHaveText(coachName);
  await page.getByRole('searchbox').fill('pressure');
  await page.getByRole('combobox', { name: 'Skill level', exact: true }).selectOption('intermediate');
  await page.getByRole('combobox', { name: 'Sport', exact: true }).selectOption('football');
  await page.getByRole('combobox', { name: 'Venue', exact: true }).selectOption('demo-velocity-arena');
  await page.getByRole('button', { name: 'Apply filters' }).click();
  await expect(page.locator('.programme-card')).toHaveCount(1);
  await page.getByRole('link', { name: 'View First Touch Under Pressure' }).click();
  await expect(page.getByRole('heading', { name: 'First Touch Under Pressure', level: 1 })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Coaching objectives' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Football pitch' })).toHaveAttribute('href', /football-pitch$/);
});

test('rotating cards use 3D on click and keep the hidden side out of the keyboard sequence', async ({ page }) => {
  await page.goto('/coaches');
  const toggle = page.getByRole('button', { name: 'Show coaching details for ' + coachName });
  const card = page.locator('.coach-card').filter({ has: page.getByRole('heading', { name: coachName }) });
  await expect(card.getByRole('link', { name: 'View profile' })).toBeVisible();
  await expect(card.getByRole('link', { name: 'Full profile' })).toHaveCount(0);
  await toggle.focus();
  await page.keyboard.press('Enter');
  const backToggle = card.getByRole('button', { name: 'Show portrait for ' + coachName });
  await expect(backToggle).toBeFocused();
  await expect(backToggle).toHaveAttribute('aria-expanded', 'true');
  await expect.poll(() => card.locator('.coach-card-body').evaluate((element) => getComputedStyle(element).transform)).toMatch(/^matrix3d\(-1,/);
  await expect(card.getByRole('link', { name: 'View profile' })).toHaveCount(0);
  await page.keyboard.press('Shift+Tab');
  await expect(card.getByRole('link', { name: 'Find programmes' })).toBeFocused();
  expect(await page.evaluate(() => getComputedStyle(document.activeElement!).outlineStyle)).toBe('solid');
  await backToggle.click();
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
});

test('touch and reduced motion expose static card details', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, viewport: { width: 390, height: 844 }, hasTouch: true, reducedMotion: 'reduce' });
  try {
    const page = await context.newPage();
    await page.goto('/coaches');
    const toggle = page.getByRole('button', { name: 'Show coaching details for ' + coachName });
    const card = page.locator('.coach-card').filter({ has: page.getByRole('heading', { name: coachName }) });
    await toggle.tap();
    await expect(card.locator('.coach-card-body')).toHaveCSS('transform', 'none');
    await card.getByRole('link', { name: 'Full profile' }).tap();
    await expect(page.getByRole('heading', { name: coachName })).toBeVisible();
  } finally {
    await context.close();
  }
});

test('public coaching pages fit eight widths and pass axe in dark, light and system themes', async ({ page }) => {
  test.setTimeout(90_000);
  await page.goto('/coaches');
  const profile = await page.getByRole('link', { name: 'View profile' }).first().getAttribute('href');
  await page.goto('/programmes');
  const programme = await page.locator('.programme-card h3 a').first().getAttribute('href');
  const routes = [
    ['/coaches', '.coach-grid'], [profile!, '.coach-profile-hero'], ['/programmes', '.programme-grid'], [programme!, '.coaching-columns'],
  ];
  for (const [path, content] of routes) {
    await page.goto(path);
    await expect(page.locator(content)).toBeVisible();
    await checkWidths(page);
    const images = page.locator('.coach-image img');
    for (const image of await images.all()) {
      await image.scrollIntoViewIfNeeded();
      await expect.poll(() => image.evaluate((node: HTMLImageElement) => node.complete && node.naturalWidth > 0)).toBe(true);
      await expect(image).toHaveCSS('object-fit', 'cover');
    }
  }
  await page.goto('/coaches');
  await page.getByRole('button', { name: 'Show coaching details for ' + coachName }).click();
  for (const theme of ['dark', 'light', 'system']) {
    await page.emulateMedia({ colorScheme: 'dark' });
    await page.getByLabel('Colour theme').selectOption(theme);
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme === 'system' ? 'dark' : theme);
    const audit = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(audit.violations.map((item) => ({ id: item.id, targets: item.nodes.map((node) => node.target) })), theme).toEqual([]);
  }
  await page.emulateMedia({ colorScheme: 'light' });
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
});

test('live empty results and a recoverable request failure have clear states', async ({ page, request }) => {
  const catalogue = await (await request.get('/api/v1/coaching/coaches/')).json();
  await page.route('**/api/v1/coaching/coaches/', (route) => route.fulfill({
    status: 503, json: { message: 'Coaching services are temporarily unavailable.' },
  }));
  await page.goto('/coaches');
  await expect(page.getByRole('alert')).toHaveText('Coaching services are temporarily unavailable.');
  await page.unroute('**/api/v1/coaching/coaches/');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.locator('.coach-card')).toHaveCount(catalogue.results.length);
  await page.getByRole('searchbox').fill('unmatched-coach-query');
  await page.getByRole('button', { name: 'Apply filters' }).click();
  await expect(page.getByText('No coaches match these filters.')).toBeVisible();
  await page.getByRole('button', { name: 'Clear filters' }).click();
  await expect(page.locator('.coach-card')).toHaveCount(catalogue.results.length);
});

test('venue admin creates, publishes, unpublishes and archives real coaching records', async ({ page }) => {
  test.skip(!adminEmail || !password || !candidate, 'Requires provisioned local browser accounts.');
  test.setTimeout(80_000);
  await signIn(page, adminEmail!, '/staff/coaching/coaches');
  await expect(page.getByRole('table', { name: 'Coaches' })).toBeVisible();
  await checkWidths(page);
  await page.getByRole('link', { name: 'New coach profile' }).click();
  await expect(page.getByRole('heading', { name: 'New coach profile' })).toBeVisible();
  await checkWidths(page);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.getByLabel('Coach account').selectOption({ label: candidate! });
  await page.getByLabel('Professional name').fill(candidate!);
  await page.getByLabel('Experience in years').fill('6');
  await page.getByLabel('Primary sport').selectOption({ label: 'Football' });
  const form = page.getByRole('heading', { name: 'New coach profile' }).locator('..');
  await form.getByRole('checkbox', { name: 'Velocity Arena Demo' }).check();
  await form.getByRole('checkbox', { name: 'Athletics' }).check();
  await page.getByLabel('Bundled portrait path').fill('/media/editorial/football-discovery.webp');
  await page.getByLabel('Biography').fill('Synthetic browser verification coach.');
  await page.getByLabel('Coaching focus').fill('Positioning and recovery.');
  await page.getByLabel('Coaching philosophy').fill('Let the drills shape the discussion.');
  await page.getByRole('button', { name: 'Add qualification' }).click();
  await page.getByLabel('Qualification 1', { exact: true }).fill('Synthetic browser-only credential');
  await page.getByLabel('Issuer 1').fill('Demonstration staff');
  await page.getByRole('button', { name: 'Create draft profile' }).click();
  await expect(page.getByText('Coach profile created as a draft.')).toBeVisible();
  const coachReference = page.url().split('/').at(-1)!;
  expect((await page.request.get('/api/v1/coaching/coaches/' + coachReference + '/')).status()).toBe(404);
  await page.getByRole('button', { name: 'Publish', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Unpublish' })).toBeVisible();
  expect((await page.request.get('/api/v1/coaching/coaches/' + coachReference + '/')).status()).toBe(200);
  await page.getByRole('navigation', { name: 'Coaching workspace' }).getByRole('link', { name: 'Training programmes' }).click();
  await page.getByRole('link', { name: 'New programme' }).click();
  await page.getByLabel('Programme name').fill(candidate! + ' Programme');
  await page.getByRole('combobox', { name: 'Venue', exact: true }).selectOption({ label: 'Velocity Arena Demo' });
  await page.getByRole('combobox', { name: 'Sport', exact: true }).selectOption({ label: 'Football' });
  await page.getByLabel('Description').fill('A synthetic verification programme.');
  await page.getByLabel('Coaching objectives').fill('Practice passing.');
  await page.getByLabel('Intended audience').fill('Adult beginners.');
  await page.getByLabel('Duration in minutes (optional)').fill('40');
  await page.getByRole('checkbox', { name: candidate!, exact: true }).check();
  await page.getByRole('checkbox', { name: 'Football pitch' }).check();
  await page.getByRole('button', { name: 'Create draft programme' }).click();
  await expect(page.getByText('Training programme created as a draft.')).toBeVisible();
  const programmeReference = page.url().split('/').at(-1)!;
  await page.getByRole('button', { name: 'Publish', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Unpublish' })).toBeVisible();
  expect((await page.request.get('/api/v1/coaching/programmes/' + programmeReference + '/')).status()).toBe(200);
  await page.goto('/staff/coaching/coaches/' + coachReference);
  await expect(page.getByRole('table', { name: 'Programme assignments' })).toContainText(candidate! + ' Programme');
  await page.getByRole('button', { name: 'Unpublish', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Unpublish or reassign');
  await page.getByRole('link', { name: candidate! + ' Programme' }).click();
  await page.getByRole('button', { name: 'Unpublish', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Publish', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Archive', exact: true }).click();
  await page.getByRole('button', { name: 'Confirm archive' }).click();
  await expect(page.getByText('Archived programmes are read-only.')).toBeVisible();
  expect((await page.request.get('/api/v1/coaching/programmes/' + programmeReference + '/')).status()).toBe(404);
  await page.goto('/staff/coaching/coaches/' + coachReference);
  await page.getByRole('button', { name: 'Archive', exact: true }).click();
  await page.getByRole('button', { name: 'Confirm archive' }).click();
  await expect(page.getByText('Archived profiles are read-only.')).toBeVisible();
});

test('coach self-service persists permitted text and excludes management and commerce', async ({ page }) => {
  test.skip(!coachEmail || !password, 'Requires a provisioned local demo coach.');
  await signIn(page, coachEmail!, '/account/coaching');
  const focus = page.getByLabel('Coaching focus');
  const initial = await focus.inputValue();
  await checkWidths(page);
  await expect(page.getByRole('table', { name: 'Programme assignments' })).toContainText('First Touch Under Pressure');
  await expect(page.getByRole('button', { name: 'Publish', exact: true })).toHaveCount(0);
  try {
    await focus.fill('Browser-verified positioning drills.');
    await page.getByRole('button', { name: 'Save professional information' }).click();
    await expect(page.getByText('Professional information saved.')).toBeVisible();
    await page.reload();
    await expect(focus).toHaveValue('Browser-verified positioning drills.');
    expect((await page.request.get('/api/v1/coaching/staff/options/')).status()).toBe(403);
    expect((await page.request.get('/api/v1/sales/leads/')).status()).toBe(403);
  } finally {
    await focus.fill(initial);
    await page.getByRole('button', { name: 'Save professional information' }).click();
    await expect(page.getByText('Professional information saved.')).toBeVisible();
  }
});
