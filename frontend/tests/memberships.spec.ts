import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Locator, type Page } from '@playwright/test';
import fixture from '../../docs/fixtures/membership-api.json' with { type: 'json' };

const disclosure = 'Inclusive of all applicable taxes (including GST)';
const widths = [320, 360, 390, 768, 1024, 1280, 1440, 1920];
const names = ['Silver', 'Gold', 'Platinum'];

function arena(page: Page) {
  return page.getByRole('region', { name: 'Membership Arena' });
}

function chooseBilling(page: Page, label: 'Annual' | 'Monthly') {
  return page.locator('.member-billing label').filter({ hasText: label }).click();
}

async function disclosures(container: Locator, expected: number) {
  const prices = container.locator('.member-price');
  await expect(prices).toHaveCount(expected);
  await expect(prices.locator('.member-price-line + .member-tax')).toHaveText(Array.from({ length: expected }, () => disclosure));
  expect(await prices.evaluateAll((items) => items.every((item) => {
    const price = item.firstElementChild?.getBoundingClientRect();
    const tax = item.lastElementChild;
    const bounds = tax?.getBoundingClientRect();
    const style = tax && getComputedStyle(tax);
    return !!price && !!bounds && !!style && bounds.width > 0 && bounds.height > 0 &&
      bounds.top >= price.bottom - 1 && bounds.top - price.bottom <= 12 && style.visibility === 'visible' && style.opacity === '1';
  }))).toBe(true);
}

test('local MySQL plans power the homepage preview, Arena, comparison, selection and plan details', async ({ page }) => {
  const writes: string[] = [];
  page.on('request', (request) => {
    if (/\/api\/v1\/(membership|subscriptions|orders|payments)/.test(request.url()) &&
      !['GET', 'HEAD', 'OPTIONS'].includes(request.method())) writes.push(request.url());
  });
  await page.goto('/');
  const preview = page.getByRole('region', { name: 'Your access. Your game.' });
  await preview.scrollIntoViewIfNeeded();
  await expect(preview.getByRole('heading', { level: 3 })).toHaveText(names);
  await disclosures(preview, 3);
  await expect(preview.locator('.member-price-line')).toHaveText(['₹999/month', '₹1,999/month', '₹3,499/month']);
  await page.getByRole('button', { name: 'Club', exact: true }).click();
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Memberships' }).click();
  await expect(page).toHaveURL(/\/memberships$/);
  const cards = arena(page).locator('.member-spread');
  await expect(cards.getByRole('heading', { level: 3 })).toHaveText(names);
  await disclosures(cards, 3);
  await expect(cards.locator('.member-price-line')).toHaveText(['₹999/month', '₹1,999/month', '₹3,499/month']);
  await expect(cards.getByText('20% · Planned')).toBeVisible();

  const table = page.getByRole('table', { name: 'Published prices and benefits by plan' });
  await disclosures(table, 6);
  await expect(table.getByRole('row', { name: /Annual savings/ })).toContainText('Save ₹6,989 (16.6%)');
  await expect(table.getByRole('row', { name: /facility discount/i })).toContainText('10% · Planned');
  await page.getByRole('radio', { name: 'Monthly' }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('radio', { name: 'Annual' })).toBeChecked();
  await expect(page).toHaveURL(/billing=annual/);
  await disclosures(cards, 3);
  await expect(cards.locator('.member-price-line')).toHaveText(['₹9,999/year', '₹19,999/year', '₹34,999/year']);
  await expect(cards.locator('.member-savings')).toHaveText([
    /Save ₹1,989 \(16\.6%\)/, /Save ₹3,989 \(16\.6%\)/, /Save ₹6,989 \(16\.6%\)/,
  ]);
  const select = cards.getByRole('button', { name: 'Select Platinum' });
  await select.focus();
  await page.keyboard.press('Enter');
  await expect(select).toHaveAttribute('aria-pressed', 'true');
  const summary = page.getByRole('region', { name: 'Selected plan' });
  await disclosures(summary, 1);
  await expect(summary.locator('.member-price-line')).toHaveText('₹34,999/year');
  await summary.getByRole('link', { name: 'View Platinum details' }).click();
  await expect(page).toHaveURL(/\/memberships\/platinum\?billing=annual$/);
  await expect(page.getByRole('heading', { name: 'Platinum membership', level: 1 })).toBeVisible();
  await disclosures(page.locator('.member-detail-page'), 1);
  await expect(page.getByRole('region', { name: 'Published plan benefits' }).getByText('10% · Planned')).toBeVisible();
  await page.goBack();
  await expect(arena(page).getByRole('button', { name: 'Select Platinum' })).toHaveAttribute('aria-pressed', 'true');
  await page.goForward();
  await expect(page.getByRole('radio', { name: 'Annual' })).toBeChecked();
  await page.getByRole('link', { name: 'Compare memberships' }).click();
  await expect(page.locator('#membership-comparison')).toBeFocused();
  expect(writes).toEqual([]);
});

test('unsupported terms, exact paise, future tiers and unconfirmed tax treatment render safely', async ({ page }) => {
  const [silver, gold, platinum] = fixture.list.plans;
  const exceptional = {
    ...platinum, slug: 'custom', name: 'Custom', appearance: 'future-style',
    prices: [{ interval: 'monthly', currency: 'INR', amountMinor: 9_007_199_254_740_991 }],
    benefits: [...platinum.benefits, { kind: 'storage', status: 'planned', name: 'Bike storage', description: 'Planned secure storage.', discountBps: null }],
  };
  const plans = [
    { ...silver, prices: [{ interval: 'weekly', currency: 'INR', amountMinor: 1 }, silver.prices[1]] },
    { ...gold, prices: [{ ...gold.prices[0], amountMinor: 199_945 }, { ...gold.prices[1], amountMinor: 2_500_000 }] },
    { ...platinum, prices: [{ ...platinum.prices[0], amountMinor: 0 }, { ...platinum.prices[1], amountMinor: 0 }] },
    exceptional,
    { ...gold, slug: 'standard', name: 'Standard', isSynthetic: false },
  ];
  await page.route('**/api/v1/membership-plans/?*', (route) => route.fulfill({ json: { ...fixture.list, plans, count: plans.length } }));
  await page.goto('/memberships');
  const cards = arena(page).locator('.member-spread');
  await expect(cards.getByText('Monthly pricing unavailable.')).toBeVisible();
  await expect(cards.locator('.member-price-line')).toHaveText(['₹1,999.45/month', '₹0/month', '₹9,00,71,99,25,47,409.91/month']);
  await expect(cards.getByText('Pricing awaits confirmed tax treatment.')).toBeVisible();
  await expect(cards.locator('.member-card').filter({ has: page.getByRole('heading', { name: 'Custom', exact: true }) }))
    .toHaveAttribute('data-appearance', 'velocity-blue');
  await disclosures(cards, 3);
  const table = page.getByRole('table');
  await expect(table.getByRole('row', { name: /Bike storage/ })).toContainText('Planned');
  await expect(table.getByRole('row', { name: /Annual savings/ }).locator('.member-savings')).toHaveCount(0);
  await chooseBilling(page, 'Annual');
  await expect(cards.locator('.member-price-line')).toHaveText(['₹9,999/year', '₹25,000/year', '₹0/year']);
  await disclosures(cards, 3);
});

test('catalogue and detail requests support loading, empty, unavailable and explicit retry', async ({ page }) => {
  let release = () => {};
  const pending = new Promise<void>((resolve) => { release = resolve; });
  let failed = true;
  await page.route('**/api/v1/membership-plans/?*', async (route) => {
    if (failed) {
      await pending;
      return route.fulfill({ status: 503 });
    }
    return route.fulfill({ json: { plans: [], count: 0, next: null, previous: null } });
  });
  await page.goto('/memberships', { waitUntil: 'domcontentloaded' });
  await expect(arena(page).getByText('Loading membership plans…')).toBeVisible();
  release();
  await expect(arena(page).getByRole('alert')).toBeVisible();
  failed = false;
  await arena(page).getByRole('button', { name: 'Try again' }).click();
  await expect(arena(page).getByRole('heading', { name: 'No published memberships' })).toBeVisible();
  await expect(page.locator('.member-price')).toHaveCount(0);
  await page.goto('/memberships/nonexistent');
  await expect(page.getByRole('heading', { name: 'Membership unavailable', level: 1 })).toBeVisible();
  await page.route('**/api/v1/membership-plans/platinum/', (route) => route.fulfill({ status: 503 }));
  await page.goto('/memberships/platinum');
  await expect(page.getByRole('alert')).toBeVisible();
  await page.unroute('**/api/v1/membership-plans/platinum/');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('heading', { name: 'Platinum membership', level: 1 })).toBeVisible();
  await disclosures(page.locator('.member-detail-page'), 1);
});

test('tax disclosures remain directly below every price across layouts, themes and billing changes', async ({ page }) => {
  test.slow();
  await page.emulateMedia({ reducedMotion: 'reduce' });
  for (const route of ['/memberships?plan=silver', '/memberships/platinum', '/']) {
    await page.goto(route);
    const home = route === '/';
    const detail = route === '/memberships/platinum';
    const surface = home ? page.locator('#home-memberships') : page.locator('.members-page');
    const priceCount = home ? 3 : detail ? 1 : 10;
    if (home) await surface.scrollIntoViewIfNeeded();
    await expect(surface.locator('.member-price')).toHaveCount(priceCount);
    for (const theme of ['dark', 'light', 'system']) {
      if (theme === 'system') await page.emulateMedia({ colorScheme: 'light' });
      await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
      await expect(page.locator('html')).toHaveAttribute('data-theme-preference', theme);
      for (const width of widths) {
        await page.setViewportSize({ width, height: 850 });
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
        await disclosures(surface, priceCount);
        if (!home) {
          await chooseBilling(page, 'Annual');
          await disclosures(surface, priceCount);
          await expect(surface.locator(detail ? '.member-card-price .member-price-line' : '.member-selection .member-price-line'))
            .toHaveText(detail ? '₹34,999/year' : '₹9,999/year');
          await chooseBilling(page, 'Monthly');
        }
      }
      if (theme !== 'system') {
        await page.setViewportSize({ width: 390, height: 850 });
        const result = await new AxeBuilder({ page }).include(home ? '#home-memberships' : '.members-page')
          .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
        expect(result.violations.map(({ id, nodes }) => ({ id, nodes: nodes.map((node) => node.target) }))).toEqual([]);
      }
    }
  }
});

test('card lighting and sticky stack settle to normal reading order under reduced motion', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 920 });
  await page.goto('/memberships');
  const card = arena(page).locator('.member-card').first();
  await expect(card).toHaveCSS('animation-name', 'members-spread');
  await card.hover({ position: { x: 65, y: 60 } });
  expect(await card.evaluate((element) => element.style.getPropertyValue('--member-light-x'))).not.toBe('');
  const chapter = page.locator('.member-stack-card');
  await expect(chapter).toHaveCount(4);
  await expect(chapter.first()).toHaveCSS('position', 'sticky');
  await chapter.nth(1).scrollIntoViewIfNeeded();
  await expect(chapter.nth(1)).toContainText('Description only');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(chapter.first()).toHaveCSS('position', 'static');
  await expect(card).toHaveCSS('animation-name', 'none');
  await expect(arena(page).locator('.member-price-line').first()).toHaveCSS('animation-name', 'none');
  const question = page.locator('summary').filter({ hasText: 'Can I purchase a membership now?' });
  await question.focus();
  await page.keyboard.press('Enter');
  await expect(question.locator('..')).toHaveAttribute('open', '');
});

test.describe('membership touch controls', () => {
  test.use({ hasTouch: true, isMobile: true, viewport: { width: 390, height: 840 } });
  test('touch can switch to annual, select a card and explore stacked benefits', async ({ page }) => {
    await page.goto('/memberships');
    await arena(page).locator('.member-billing label').filter({ hasText: 'Annual' }).tap();
    await expect(page.getByRole('radio', { name: 'Annual' })).toBeChecked();
    await arena(page).getByRole('button', { name: 'Select Silver' }).tap();
    await disclosures(page.getByRole('region', { name: 'Selected plan' }), 1);
    await expect(page.locator('.member-stack-card').first()).toHaveCSS('position', 'static');
    const question = page.locator('summary').filter({ hasText: 'How will the digital athlete pass work?' });
    await question.tap();
    await expect(question.locator('..')).toContainText('Pass issuance and verification are planned.');
  });
});
