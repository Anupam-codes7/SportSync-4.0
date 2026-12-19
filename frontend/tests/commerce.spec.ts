import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import fixture from '../../docs/fixtures/membership-api.json' with { type: 'json' };
import { financialDocuments } from './fixtures/financial-documents';

const orderReference = 'ORD-' + '1'.repeat(30);
const paymentReference = 'PAY-' + '2'.repeat(30);
const leadReference = 'LEAD-' + '3'.repeat(30);
const venue = { slug: 'demo-velocity-arena', name: 'Velocity Arena Demo' };
const timestamp = '2026-12-12T15:00:00+05:30';
const buyer = { id: 10, email: 'buyer@example.test' };
const order = { reference: orderReference, status: 'pending_payment', customer: buyer, plan: { slug: 'silver', name: 'Silver', version: 1 },
  planScope: { type: 'global', venue: null }, originatingVenue: venue, interval: 'monthly', totalAmountMinor: 99900,
  baseAmountMinor: 99900, taxAmountMinor: 0, termsSnapshot: { isSynthetic: true, benefits: fixture.list.plans[0].benefits },
  createdAt: timestamp, expiresAt: '2026-12-13T15:00:00+05:30', paidAt: null, cancelledAt: null, cancellationReason: '' };
const payment = { reference: paymentReference, orderReference, method: 'offline_upi', status: 'submitted', amountMinor: 99900,
  createdAt: timestamp, reviewedAt: null, claimedPaidAt: null, receivedAt: null, receivedAmountMinor: null,
  maskedExternalReference: '••••1234', outcomeReason: null, recordedBy: { id: buyer.id, name: 'Test Buyer' }, venueSlug: venue.slug };
const lead = { reference: leadReference, venue, customer: buyer, status: 'qualified', prospect: { name: '', email: '', phone: '' },
  interestedPlanSlug: 'silver', preferredInterval: 'monthly', followUpAt: null, notes: 'Synthetic membership enquiry' };
const disclosure = 'Inclusive of all applicable taxes (including GST)';

async function identity(page: Page, role?: string, id = buyer.id, verified = true) {
  await page.route('**/api/v1/auth/session/', (route) => route.fulfill({ json: { csrfToken: 'fixture-csrf', googleClientId: null, user: {
    id, email: buyer.email, firstName: 'Test', lastName: 'Actor', status: verified ? 'active' : 'pending_verification',
    emailVerified: verified, isPlatformSuperadmin: false, googleLinked: false, venueRoles: role ? [{ role, venueSlug: venue.slug }] : [],
  } } }));
}

async function offers(page: Page, global = false) {
  const plans = fixture.list.plans.map((plan) => ({ ...plan, ...(global && { scope: { type: 'global', venue: null } }),
    availability: { ...plan.availability, checkoutEnabled: true } }));
  await page.route('**/api/v1/membership-plans/**', (route) => {
    const path = new URL(route.request().url()).pathname;
    const plan = plans.find((entry) => path.endsWith(`/${entry.slug}/`));
    return route.fulfill({ json: plan ?? { plans, count: plans.length, next: null, previous: null } });
  });
}

test('checkout retries an uncertain order with the same key, then shows a claim without activation', async ({ page }) => {
  await identity(page); await offers(page, true);
  const keys: string[] = [];
  let submitted = false;
  let fresh = false;
  await page.route('**/api/v1/venues/?**', (route) => route.fulfill({ json: { venues: [{ ...venue, description: 'Synthetic venue',
    isSynthetic: true, timeZone: 'Asia/Kolkata', sports: [] }], count: 1, next: null, previous: null } }));
  await page.route('**/api/v1/auth/reauthenticate/', (route) => { fresh = true; return route.fulfill({ status: 204 }); });
  await page.route('**/api/v1/orders/', (route) => {
    if (route.request().method() === 'GET') return route.fulfill({ json: { orders: [order], count: 1 } });
    const headers = route.request().headers();
    keys.push(headers['idempotency-key']);
    expect(headers['x-csrftoken']).toBe('fixture-csrf');
    expect(route.request().postDataJSON()).toEqual({ planSlug: 'silver', planVersion: 1, interval: 'monthly', venueSlug: venue.slug });
    return keys.length === 1 ? route.abort() : route.fulfill({ json: { order } });
  });
  await page.route(`**/api/v1/orders/${orderReference}/`, (route) => route.fulfill({ json: { order } }));
  await page.route(`**/api/v1/orders/${orderReference}/payments/**`, (route) => {
    if (route.request().method() === 'GET') return route.fulfill({ json: { payments: submitted ? [payment] : [], nextOffset: null } });
    expect(route.request().postDataJSON()).toEqual({ method: 'offline_upi', amountMinor: 99900, externalReference: 'SYNTH-1234' });
    if (!fresh) return route.fulfill({ status: 403, json: { code: 'fresh_authentication_required', message: 'Confirm your password again.' } });
    submitted = true;
    return route.fulfill({ status: 201, json: { payment } });
  });
  await page.goto('/memberships/silver/checkout?billing=monthly');
  await page.getByLabel('Order venue').selectOption(venue.slug);
  await expect(page.getByText(disclosure)).toBeVisible();
  await page.getByRole('button', { name: 'Create pending order' }).click();
  await expect(page.getByRole('alert')).toContainText('outcome is unknown');
  await page.reload();
  await page.getByRole('button', { name: 'Create pending order' }).click();
  expect(keys).toHaveLength(2); expect(keys[0]).toBe(keys[1]);
  await expect(page).toHaveURL(new RegExp('/account/orders/' + orderReference));
  await expect(page.getByRole('option', { name: 'Cash' })).toHaveCount(0);
  await expect(page.getByRole('option', { name: 'External card terminal' })).toHaveCount(0);
  await page.getByLabel('Recorded amount in INR').fill('999');
  await page.getByLabel('Transaction reference').fill('SYNTH-1234');
  await page.getByRole('button', { name: 'Submit payment claim' }).click();
  await page.getByLabel('Current password').fill('fixture password');
  await page.getByRole('button', { name: 'Confirm password' }).click();
  await expect(page.getByText('Password confirmed.', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Submit payment claim' }).click();
  await expect(page.getByText('Submitted · awaiting verification')).toBeVisible();
  await expect(page.getByRole('link', { name: /Digital Athlete Pass/ })).toHaveCount(0);
  await page.getByRole('link', { name: 'Back to my orders' }).click();
  await expect(page.getByRole('heading', { name: 'My membership orders' })).toBeVisible();
  await expect(page.getByText('Pending payment', { exact: true }).last()).toBeVisible();
});

test('sales can assist an associated customer and reception can record without order creation or verification', async ({ page }) => {
  await identity(page, 'sales_executive', 20); await offers(page);
  await page.route('**/api/v1/sales/leads/**', (route) => route.fulfill({ json: new URL(route.request().url()).pathname.endsWith(leadReference + '/') ? { lead } : { leads: [lead], count: 1 } }));
  await page.route('**/api/v1/sales/orders/**', (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/refunds/')) return route.fulfill({ json: { refunds: [], eligibleSources: [] } });
    if (route.request().method() === 'POST' && path.endsWith('/orders/')) {
      expect(route.request().postDataJSON()).toMatchObject({ customerId: buyer.id, leadReference, planVersion: 1, venueSlug: venue.slug });
      return route.fulfill({ status: 201, json: { order } });
    }
    if (route.request().method() === 'POST') {
      expect(route.request().postDataJSON()).toEqual({ method: 'cash', amountMinor: 99900 });
      return route.fulfill({ status: 201, json: { payment } });
    }
    return route.fulfill({ json: path.endsWith('/payments/') ? { payments: [payment], nextOffset: null } : path.endsWith('/orders/') ? { orders: [order], count: 1 } : { order } });
  });
  await page.goto('/commerce');
  await expect(page.getByRole('link', { name: buyer.email })).toBeVisible();
  await page.getByRole('link', { name: buyer.email }).click();
  await expect(page.getByRole('option', { name: 'Converted' })).toHaveCount(0);
  await page.getByRole('button', { name: 'Create staff-assisted order' }).click();
  await expect(page).toHaveURL(new RegExp('/commerce/orders/' + orderReference));
  await identity(page, 'receptionist', 30);
  await page.goto('/commerce?tab=orders');
  await expect(page.getByRole('table', { name: 'Venue commerce orders' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Find customer for this venue' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Create staff-assisted order' })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Payment review' })).toHaveCount(0);
  await page.getByRole('link', { name: new RegExp(orderReference) }).click();
  await expect(page.getByRole('option', { name: 'External card terminal' })).toHaveCount(1);
  await page.getByLabel('Recorded amount in INR').fill('999');
  await page.getByRole('button', { name: 'Record payment claim' }).click();
  await expect(page.getByText(/must confirm funds before activation/)).toBeVisible();
});

test('independent reviewer verifies with fresh proof and customer can reach the documents after a paid response', async ({ page }) => {
  await identity(page, 'admin', 40);
  let current = payment;
  let fresh = false;
  await page.route('**/api/v1/auth/reauthenticate/', (route) => { fresh = true; return route.fulfill({ status: 204 }); });
  await page.route('**/api/v1/sales/payments/**', (route) => {
    if (route.request().method() === 'GET') return route.fulfill({ json: { payments: [current], nextOffset: null } });
    if (!fresh) return route.fulfill({ status: 403, json: { code: 'fresh_authentication_required', message: 'Confirm your password.' } });
    expect(route.request().postDataJSON()).toMatchObject({ receivedAmountMinor: 99900, evidenceReference: 'DEMO-EVIDENCE-1234' });
    current = { ...payment, status: 'verified' };
    return route.fulfill({ json: { payment: current } });
  });
  await page.route(`**/api/v1/*orders/${orderReference}/`, (route) => route.fulfill({ json: { order: { ...order, status: 'paid', paidAt: timestamp } } }));
  await page.route(`**/api/v1/sales/orders/${orderReference}/`, (route) => route.fulfill({ json: { order } }));
  await page.route(`**/api/v1/orders/${orderReference}/payments/**`, (route) => route.fulfill({ json: { payments: [current], nextOffset: null } }));
  await page.route(`**/api/v1/orders/${orderReference}/receipt/`, (route) => route.fulfill({ json: financialDocuments }));
  await page.goto('/commerce?tab=payments');
  await page.getByRole('link', { name: `Review ${paymentReference}` }).click();
  await expect(page.getByText('Recorded by Test Buyer')).toBeVisible();
  await page.getByLabel('Confirmed amount in INR').fill('999');
  await page.getByLabel('Funds received at', { exact: false }).fill('2026-12-12T12:00');
  await page.getByLabel('Reconciliation evidence reference').fill('DEMO-EVIDENCE-1234');
  await page.getByRole('checkbox', { name: /independently confirmed/ }).check();
  await page.getByRole('button', { name: 'Confirm received funds' }).click();
  await page.getByLabel('Current password').fill('fixture password');
  await page.getByRole('button', { name: 'Confirm password' }).click();
  await page.getByRole('button', { name: 'Confirm received funds' }).click();
  await expect(page.getByText('Payment verified and membership activated.')).toBeVisible();
  await identity(page);
  await page.goto('/account/orders/' + orderReference);
  await expect(page.getByRole('link', { name: /Digital Athlete Pass/ })).toBeVisible();
  await page.getByRole('link', { name: 'View invoice and receipt' }).click();
  const paidReceipt = page.getByRole('article', { name: 'Verified payment receipt' });
  await expect(paidReceipt.getByText('DEMONSTRATION DOCUMENT — NOT A STATUTORY TAX INVOICE')).toBeVisible();
  await expect(paidReceipt.getByText(disclosure)).toBeVisible();
});

test('terminal orders, role denial, venue denial and maker-checker restrictions remove unsafe actions', async ({ page }) => {
  await identity(page, 'admin', buyer.id);
  await page.route('**/api/v1/sales/payments/**', (route) => route.fulfill({ json: { payments: [payment], nextOffset: null } }));
  await page.route(`**/api/v1/sales/orders/${orderReference}/`, (route) => route.fulfill({ json: { order } }));
  await page.goto('/commerce/payments/' + paymentReference);
  await expect(page.getByText('A separate authorized reviewer must decide this claim.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Confirm received funds' })).toHaveCount(0);
  await page.route(`**/api/v1/sales/orders/${orderReference}/`, (route) => route.fulfill({ status: 404, json: { code: 'order_not_found', message: 'Order unavailable.' } }));
  await page.goto('/commerce/orders/' + orderReference);
  await expect(page.getByRole('alert')).toHaveText('Order unavailable.');
  await identity(page, 'coach', 41);
  await page.goto('/commerce');
  await expect(page.getByRole('heading', { name: 'Access unavailable' })).toBeVisible();
  await identity(page);
  for (const status of ['expired', 'cancelled']) {
    await page.route(`**/api/v1/orders/${orderReference}/`, (route) => route.fulfill({ json: { order: { ...order, status } } }));
    await page.route(`**/api/v1/orders/${orderReference}/payments/**`, (route) => route.fulfill({ json: { payments: [], nextOffset: null } }));
    await page.goto('/account/orders/' + orderReference);
    await expect(page.locator('[data-state="' + status + '"]')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Submit payment claim' })).toHaveCount(0);
    await expect(page.getByText('Cancel this order')).toHaveCount(0);
  }
});

test('commerce checkout fits all eight widths in dark, light and system and preserves disclosure with reduced motion', async ({ page }) => {
  await identity(page); await offers(page);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/memberships/silver/checkout?billing=annual');
  await expect(page.getByText(disclosure)).toBeVisible();
  for (const theme of ['dark', 'light', 'system']) {
    await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
    for (const width of [1920, 1440, 1280, 1024, 768, 390, 360, 320]) {
      await page.setViewportSize({ width, height: 870 });
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      await expect(page.getByText(disclosure)).toBeVisible();
    }
    if (theme !== 'system') {
      const scan = await new AxeBuilder({ page }).include('.commerce-page').withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze();
      expect(scan.violations.map((issue) => issue.id)).toEqual([]);
    }
  }
});

test('order and staff review layouts retain controls on mobile and desktop in both themes', async ({ page }) => {
  await identity(page, 'admin', 40);
  await page.route('**/api/v1/sales/payments/**', (route) => route.fulfill({ json: { payments: [payment], nextOffset: null } }));
  await page.route(`**/api/v1/sales/orders/${orderReference}/`, (route) => route.fulfill({ json: { order } }));
  await page.route(`**/api/v1/sales/orders/${orderReference}/payments/**`, (route) => route.fulfill({ json: { payments: [payment], nextOffset: null } }));
  await page.route(`**/api/v1/sales/orders/${orderReference}/refunds/`, (route) => route.fulfill({ json: { refunds: [], eligibleSources: [] } }));
  for (const path of ['/commerce/payments/' + paymentReference, '/commerce/orders/' + orderReference]) {
    await page.goto(path);
    await expect(page.getByText(disclosure)).toBeVisible();
    for (const theme of ['dark', 'light']) {
      await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
      for (const width of [1920, 1440, 1280, 1024, 768, 390, 360, 320]) {
        await page.setViewportSize({ width, height: 870 });
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      }
      const scan = await new AxeBuilder({ page }).include('.commerce-page').withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze();
      expect(scan.violations.map((issue) => issue.id)).toEqual([]);
    }
  }
});
