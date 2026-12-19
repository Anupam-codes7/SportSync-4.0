import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const password = process.env.SPORTSYNC_EQUIPMENT_PASSWORD;
const customer = process.env.SPORTSYNC_EQUIPMENT_CUSTOMER;
const admin = process.env.SPORTSYNC_EQUIPMENT_ADMIN;
const fixture = process.env.SPORTSYNC_EQUIPMENT_ITEM;
const fixtureName = process.env.SPORTSYNC_EQUIPMENT_NAME;
const widths = [1920, 1440, 1280, 1024, 768, 390, 360, 320];

async function checkWidths(page: Page) {
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth), { message: `width ${width}` }).toBeLessThanOrEqual(width);
  }
}

async function login(page: Page, email: string, path: string) {
  await page.goto(path);
  await expect(page).toHaveURL(/\/login\?next=/);
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password!);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(path);
}

function venueTime(minutes: number) {
  const date = new Date(Date.now() + minutes * 60_000);
  const fmt = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  const parts = Object.fromEntries(fmt.formatToParts(date).map((piece) => [piece.type, piece.value]));
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}

async function book(page: Page, path: string, minutes: number, quantity: number) {
  await page.goto(path);
  await page.getByLabel('Collection time').fill(venueTime(minutes));
  await page.getByLabel('Expected return').fill(venueTime(minutes + 65));
  await page.getByRole('spinbutton', { name: 'Quantity', exact: true }).fill(String(quantity));
  await page.getByRole('button', { name: 'Check availability' }).click();
  await expect(page.getByText(/available for these dates/)).toBeVisible();
  await page.getByRole('button', { name: 'Reserve equipment' }).click();
  const dialog = page.getByRole('dialog', { name: 'Confirm equipment reservation' });
  await expect(dialog.getByRole('button', { name: 'Back' })).toBeFocused();
  await dialog.getByRole('button', { name: 'Confirm', exact: true }).click();
  await expect(page.getByText('Equipment reservation confirmed.')).toBeVisible();
}

test('public catalogue filters real equipment and the original viewer supports mouse, keyboard and themes', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Club', exact: true }).click();
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Equipment' }).click();
  await page.getByRole('link', { name: 'Graphite practice racquet' }).waitFor();
  await page.getByRole('searchbox', { name: 'Search' }).fill('graphite');
  await page.getByRole('combobox', { name: 'Sport', exact: true }).selectOption('badminton');
  await page.getByRole('combobox', { name: 'Venue', exact: true }).selectOption('demo-velocity-arena');
  await page.getByRole('button', { name: 'Apply filters' }).click();
  await expect(page.locator('.equipment-card')).toHaveCount(1);
  await checkWidths(page);
  await page.getByRole('link', { name: 'Graphite practice racquet' }).click();
  await expect(page.getByRole('region', { name: 'Spin Viewer' })).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 900 });
  const canvas = page.locator('.spin-viewer canvas');
  const box = (await canvas.boundingBox())!;
  const rotation = page.getByLabel('Rotation', { exact: true });
  await expect(rotation).toHaveText('24°');
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 90, box.y + box.height / 2, { steps: 4 });
  await page.mouse.up();
  await expect(rotation).not.toHaveText('24°');
  await page.getByRole('button', { name: 'Reset view' }).click();
  await page.getByRole('button', { name: 'Rotate right' }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(rotation).toHaveText('48°');
  await page.getByRole('button', { name: 'Grip' }).click();
  await expect(page.getByText('Textured grip section for control on repeated strokes.')).toBeVisible();
  await checkWidths(page);
  await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'dark' });
  await page.getByRole('button', { name: 'Reset view' }).click();
  await expect(rotation).toHaveText('24°');
  for (const theme of ['dark', 'light', 'system']) {
    await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme === 'light' ? 'light' : 'dark');
    const axe = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(axe.violations.map((item) => item.id), theme).toEqual([]);
  }
});

test('touch rotation and static details work on a small screen', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, hasTouch: true, viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' });
  try {
    const page = await context.newPage();
    await page.goto('/equipment');
    await page.getByRole('link', { name: 'Low-profile marker cones' }).click();
    const opening = page.getByRole('button', { name: 'Centre opening' });
    await opening.tap();
    await expect(opening).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByText('The opening allows the markers to stack between sessions.')).toBeVisible();
    const rotation = page.getByLabel('Rotation', { exact: true });
    await expect(rotation).toHaveText('55°');
    const canvas = page.locator('.spin-viewer canvas');
    await canvas.scrollIntoViewIfNeeded();
    const box = (await canvas.boundingBox())!;
    const cdp = await context.newCDPSession(page);
    const start = { x: Math.round(box.x + 90), y: Math.round(box.y + box.height / 2), id: 1 };
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [start] });
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ ...start, x: start.x + 60 }] });
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    await expect(rotation).toHaveText('94°');
  } finally { await context.close(); }
});

test('live customer and staff handle booking, guarded issue, partial returns, maintenance and cancellation', async ({ page, browser, baseURL }) => {
  test.skip(!password || !customer || !admin || !fixture || !fixtureName, 'Requires isolated local equipment accounts.');
  test.setTimeout(85_000);
  const context = await browser.newContext({ baseURL });
  try {
    const athlete = await context.newPage();
    const itemPath = '/equipment/' + fixture;
    await login(athlete, customer!, '/account/equipment');
    await athlete.goto('/staff/equipment');
    await expect(athlete.getByRole('alert')).toContainText('does not have equipment workspace access');
    await login(page, admin!, '/staff/equipment');
    await page.getByRole('button', { name: fixtureName!, exact: true }).click();
    await page.getByRole('combobox', { name: 'Inventory action' }).selectOption('adjust');
    await page.getByLabel('Reason', { exact: true }).fill('Synthetic browser count');
    await page.getByRole('spinbutton', { name: 'New total quantity' }).fill('4');
    await page.getByLabel('Confirm your password').fill(password!);
    await page.getByRole('button', { name: 'Record operation' }).click();
    await expect(page.getByText('Inventory operation recorded.')).toBeVisible();
    await book(athlete, itemPath, -1, 2);
    await page.reload();
    await page.getByRole('searchbox', { name: 'Search inventory' }).fill(fixtureName!);
    await page.getByRole('button', { name: 'Apply filters' }).click();
    const rental = page.locator('article').filter({ hasText: fixtureName! });
    await rental.getByText('Loan operations').click();
    await rental.getByRole('button', { name: 'Confirm physical issue' }).click();
    await expect(page.getByText('Equipment issued.')).toBeVisible();
    await rental.getByText('Loan operations').click();
    await rental.getByRole('spinbutton', { name: 'Units returned now' }).fill('1');
    await rental.getByRole('spinbutton', { name: 'Damaged units in this return' }).fill('1');
    await rental.getByRole('button', { name: 'Confirm physical return' }).click();
    await expect(rental).toContainText('1 returned');
    await rental.getByRole('spinbutton', { name: 'Damaged units in this return' }).fill('0');
    await rental.getByRole('button', { name: 'Confirm physical return' }).click();
    await expect(rental.getByText('returned', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: fixtureName!, exact: true }).click();
    await page.getByRole('combobox', { name: 'Inventory action' }).selectOption('maintenance');
    await page.getByLabel('Reason', { exact: true }).fill('Inspect returned demo unit');
    await page.getByRole('spinbutton', { name: 'Quantity held' }).fill('1');
    await page.getByRole('combobox', { name: 'Inspection condition', exact: true }).selectOption('damaged');
    await page.getByRole('checkbox', { name: 'Transfer units already recorded as damaged' }).check();
    await page.getByRole('button', { name: 'Record operation' }).click();
    await page.getByRole('combobox', { name: 'Inventory action' }).selectOption('clear');
    await page.getByRole('combobox', { name: 'Open hold' }).selectOption({ label: '1 units · Inspect returned demo unit' });
    await page.getByLabel('Clearance notes').fill('Synthetic inspection cleared');
    await page.getByRole('button', { name: 'Record operation' }).click();
    await expect(page.getByRole('combobox', { name: 'Open hold' }).locator('option')).toHaveCount(1);
    await checkWidths(page);
    await book(athlete, itemPath, 120, 1);
    await athlete.getByRole('link', { name: 'View my equipment' }).click();
    await athlete.getByRole('button', { name: 'Cancel reservation', exact: true }).click();
    await athlete.getByRole('dialog', { name: 'Cancel equipment reservation' }).getByRole('button', { name: 'Confirm', exact: true }).click();
    await expect(athlete.getByText('Equipment reservation cancelled.')).toBeVisible();
    await expect(athlete.getByText('returned', { exact: true })).toBeVisible();
    await expect(athlete.getByText('cancelled', { exact: true })).toBeVisible();
    await checkWidths(athlete);
  } finally { await context.close(); }
});
