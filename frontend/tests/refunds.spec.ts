import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { financialDocuments, financialOrder, issuedAt } from './fixtures/financial-documents';

const orderPath = '/account/orders/' + financialOrder;
const payment = financialDocuments.snapshot.paymentReference;
const refund = 'RFN-' + '6'.repeat(30);
const evidence = 'RFE-' + '7'.repeat(30);
const reconciliation = 'REC-' + '8'.repeat(30);
const adjustment = 'ADJ-' + '9'.repeat(30);
const notice = 'DEMONSTRATION DOCUMENT — NOT A STATUTORY CREDIT NOTE';
const venue = { slug: 'demo-velocity-arena', name: 'Velocity Arena Demo' };

async function session(page: Page, role?: string) {
  await page.route('**/api/v1/auth/session/', (route) => route.fulfill({ json: { csrfToken: 'synthetic-csrf', googleClientId: null, user: {
    id: role ? 20 : 10, email: 'athlete@example.test', firstName: 'Synthetic', lastName: 'Actor', status: 'active',
    emailVerified: true, isPlatformSuperadmin: false, googleLinked: false, venueRoles: role ? [{ role, venueSlug: venue.slug }] : [],
  } } }));
}

const request = { reference: refund, orderReference: financialOrder, paymentReference: payment, decision: 'requested', reason: 'purchase_error',
  requestedAt: issuedAt, decidedAt: null, approvedAmountMinor: 0, returnedAmountMinor: 0, returnedAt: null, resolutionPending: false,
  finalizedAt: null, adjustmentReference: null, canWithdraw: true, underReconciliation: false, payoutStarted: false };

test('customer requests their eligible refund and can withdraw before payout work', async ({ page }) => {
  await session(page);
  const order = { reference: financialOrder, status: 'paid', customer: { id: 10, email: 'athlete@example.test' },
    plan: financialDocuments.snapshot.plan, planScope: { type: 'global', venue: null }, originatingVenue: venue,
    interval: 'annual', totalAmountMinor: 999900, termsSnapshot: { isSynthetic: true, benefits: [] },
    createdAt: issuedAt, paidAt: issuedAt, expiresAt: issuedAt, cancelledAt: null };
  await page.route(`**/api/v1/orders/${financialOrder}/`, (route) => route.fulfill({ json: { order } }));
  await page.route(`**/api/v1/orders/${financialOrder}/payments/**`, (route) => route.fulfill({ json: { payments: [], nextOffset: null } }));
  await page.route(`**/api/v1/orders/${financialOrder}/receipt/`, (route) => route.fulfill({ json: financialDocuments }));
  let current: typeof request | null = null;
  await page.route(`**/api/v1/orders/${financialOrder}/refunds/`, (route) => {
    if (route.request().method() === 'POST') {
      expect(route.request().headers()['x-csrftoken']).toBe('synthetic-csrf');
      expect(route.request().headers()['idempotency-key']).toBeTruthy();
      expect(route.request().postDataJSON()).toEqual({ paymentReference: payment, reason: 'purchase_error', supportReference: 'SYNTH-TICKET-41' });
      current = request;
      return route.fulfill({ status: 201, json: { refund: current } });
    }
    return route.fulfill({ json: { refunds: current ? [current] : [], eligibleSources: current ? [] : [{ paymentReference: payment, reasons: ['purchase_error'] }] } });
  });
  await page.route(`**/api/v1/orders/refunds/${refund}/withdraw/`, (route) => {
    current = { ...request, decision: 'withdrawn', canWithdraw: false };
    return route.fulfill({ json: { refund: current } });
  });
  await page.goto(orderPath);
  await page.getByText('Request a refund', { exact: true }).click();
  await page.getByLabel('Supporting record reference').fill('SYNTH-TICKET-41');
  await page.getByRole('checkbox', { name: /confirm this request/ }).check();
  await page.getByRole('button', { name: 'Submit refund request' }).click();
  await expect(page.getByText('Purchase error · Refund requested')).toBeVisible();
  await expect(page.getByText(/Independently verified return/)).toHaveCount(0);
  await page.getByRole('button', { name: 'Withdraw request' }).click();
  await expect(page.getByText('Purchase error · Withdrawn')).toBeVisible();
});

test('staff requires fresh proof for approval and retries resolution pending without another payout', async ({ page }) => {
  await session(page, 'admin');
  let fresh = false;
  let approval = false;
  let verified = false;
  let finalized = false;
  let recorded = false;
  const current = () => ({ ...request, canWithdraw: false, canDecide: !approval, canRecord: approval, canAudit: true,
    canStart: approval && !recorded, decision: approval ? 'approved' : 'requested', approvedAmountMinor: approval ? 999900 : 0,
    returnedAmountMinor: verified ? 999900 : 0, returnedAt: verified ? issuedAt : null, finalizedAt: finalized ? issuedAt : null,
    resolutionPending: verified && !finalized, canFinalize: verified && !finalized, adjustmentReference: finalized ? adjustment : null,
    expectedAmountMinor: 999900, eligibilityType: 'order_correction', maskedSupport: '••••0041', evidence: recorded ? [{
      reference: evidence, method: 'bank_transfer', amountMinor: 999900, returnedAt: issuedAt, status: verified ? 'verified' : 'recorded',
      maskedReference: '••••5512', maskedDestination: '••••0003', destinationKind: 'original_payer', recordedBy: 'Synthetic maker', canReview: !verified,
    }] : [] });
  await page.route('**/api/v1/auth/reauthenticate/', (route) => { fresh = true; return route.fulfill({ status: 204 }); });
  await page.route(`**/api/v1/sales/refunds/${refund}/**`, (route) => {
    if (route.request().method() === 'POST') {
      const path = new URL(route.request().url()).pathname;
      if (!fresh) return route.fulfill({ status: 403, json: { code: 'fresh_authentication_required', message: 'Confirm your password.' } });
      if (path.endsWith('/approve/')) { approval = true; expect(route.request().postDataJSON()).toMatchObject({ confirmedEligible: true, evidenceType: 'order_correction' }); }
      if (path.endsWith('/record/')) { recorded = true; expect(route.request().postDataJSON()).toMatchObject({ amountMinor: 999900, destinationKind: 'original_payer' }); }
      if (path.endsWith('/verify/')) { verified = true; expect(route.request().postDataJSON()).toMatchObject({ confirmedReturn: true, confirmedDestination: true }); }
      if (path.endsWith('/finalize/')) { finalized = true; expect(route.request().postDataJSON()).toEqual({}); }
    }
    return route.fulfill({ json: { refund: current() } });
  });
  await page.goto('/commerce/refunds/' + refund);
  await page.getByLabel('Independent eligibility evidence reference').fill('SYNTH-APPROVAL-51');
  await page.getByRole('checkbox', { name: /reviewed the case-specific evidence/ }).check();
  await page.getByRole('button', { name: 'Approve and reserve amount' }).click();
  await page.getByLabel('Current password').fill('synthetic fixture');
  await page.getByRole('button', { name: 'Confirm password' }).click();
  await expect(page.getByText(/Password confirmed/)).toBeVisible();
  await page.getByRole('button', { name: 'Approve and reserve amount' }).click();
  await expect(page.getByText(/Approved · amount reserved/)).toBeVisible();
  await expect(page.getByText(/Independently verified return/)).toHaveCount(0);
  await page.getByText('Record a return attempt').click();
  await page.getByLabel('Method').selectOption('bank_transfer');
  await page.getByLabel('Returned amount in INR').fill('9999');
  await page.getByLabel('Returned at (device time zone)').fill('2026-12-13T16:00');
  await page.getByLabel('Return movement reference').fill('SYNTH-RETURN-5512');
  await page.getByLabel('Destination evidence reference').fill('SYNTH-PAYER-0003');
  await page.getByRole('button', { name: 'Record return evidence' }).click();
  await expect(page.getByText(/Recorded by Synthetic maker/)).toBeVisible();
  await page.getByLabel('Independent return evidence reference').fill('SYNTH-CHECK-5512');
  await page.getByRole('checkbox', { name: /confirmed this return movement/ }).check();
  await page.getByRole('checkbox', { name: /confirmed the authorized destination/ }).check();
  await page.getByRole('button', { name: 'Review confirmed returned funds' }).click();
  await expect(page.getByRole('heading', { name: 'Resolution pending' })).toBeVisible();
  await page.getByRole('button', { name: 'Retry finalization' }).click();
  await expect(page.getByRole('link', { name: 'View financial adjustment' })).toBeVisible();
});

test('reconciliation resolves a duplicate claim without a payment row', async ({ page }) => {
  await session(page, 'admin');
  let resolved = false;
  const data = () => ({ reference: reconciliation, orderReference: financialOrder, kind: 'duplicate_claim', status: resolved ? 'resolved' : 'open',
    openedAt: issuedAt, outcome: resolved ? 'duplicate_claim' : '', paymentReference: null, refundReference: null, reason: null,
    maskedReference: '••••5512', confirmedReceivedMinor: null, canReview: !resolved });
  await page.route('**/api/v1/sales/reconciliations/?**', (route) => route.fulfill({ json: { cases: [data()], nextOffset: null } }));
  await page.route(`**/api/v1/sales/reconciliations/${reconciliation}/`, (route) => {
    if (route.request().method() === 'POST') {
      expect(route.request().postDataJSON()).toMatchObject({ action: 'confirm_duplicate', confirmed: true }); resolved = true;
    }
    return route.fulfill({ json: { case: data() } });
  });
  await page.goto('/commerce?tab=reconciliation');
  await page.getByRole('link', { name: `Review ${reconciliation}` }).click();
  await page.getByLabel('Independent reconciliation reference').fill('SYNTH-MATCH-5512');
  await page.getByRole('checkbox', { name: /same underlying money movement/ }).check();
  await page.getByRole('button', { name: 'Confirm duplicate movement' }).click();
  await expect(page.getByText('Duplicate claim · Resolved')).toBeVisible();
});

test('adjustment keeps its historical figures, fits all widths and prints the demonstration notice', async ({ page }) => {
  await session(page);
  await page.route(`**/api/v1/orders/adjustments/${adjustment}/`, (route) => route.fulfill({ json: {
    reference: adjustment, issuedAt, snapshot: { synthetic: true, notice, type: 'invoice_adjustment', amountMinor: 999900,
      orderReference: financialOrder, paymentReference: payment, currency: 'INR', refundReference: refund,
      returnReference: evidence, originalInvoiceReference: financialDocuments.invoice.reference, verifiedAt: issuedAt,
      maskedExternalReference: '••••5512', method: 'bank_transfer', invoiceSnapshot: financialDocuments.snapshot },
  } }));
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto(orderPath + '/adjustments/' + adjustment);
  await expect(page.getByText(notice)).toBeVisible();
  await expect(page.getByText('₹500', { exact: true })).toBeVisible();
  for (const theme of ['dark', 'light', 'system']) {
    await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
    for (const width of [1920, 1440, 1280, 1024, 768, 390, 360, 320]) {
      await page.setViewportSize({ width, height: 900 });
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    }
    const scan = await new AxeBuilder({ page }).include('.financial-page').withTags(['wcag2a', 'wcag2aa']).analyze();
    expect(scan.violations.map((violation) => violation.id)).toEqual([]);
  }
  await page.emulateMedia({ media: 'print' });
  await expect(page.getByRole('button', { name: 'Print adjustment' })).toBeHidden();
  await expect(page.getByText(notice)).toBeVisible();
  expect((await page.pdf({ preferCSSPageSize: true })).toString('latin1')).toMatch(/\/Count 1\b/);
});
