import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { demoNotice, disclosure, financialDocuments, financialOrder, issuedAt } from './fixtures/financial-documents';

const orderPath = '/account/orders/' + financialOrder;
const documentsPath = orderPath + '/documents';
const documentsAPI = '**/api/v1/orders/' + financialOrder + '/receipt/';
const account = {
  id: 10, email: 'athlete@example.test', firstName: 'Synthetic', lastName: 'Athlete', status: 'active',
  emailVerified: true, isPlatformSuperadmin: false, googleLinked: false, venueRoles: [],
};
const order = {
  reference: financialOrder, status: 'paid', customer: account, plan: financialDocuments.snapshot.plan,
  planScope: { type: 'global', venue: null }, originatingVenue: financialDocuments.snapshot.venue,
  interval: 'annual', totalAmountMinor: 999900, baseAmountMinor: 949900, taxAmountMinor: 50000,
  termsSnapshot: { isSynthetic: true, benefits: [] }, createdAt: issuedAt, expiresAt: '2026-12-14T15:30:00+05:30',
  paidAt: issuedAt, cancelledAt: null, cancellationReason: '',
};

async function session(page: Page, user: typeof account | null = account) {
  await page.route('**/api/v1/auth/session/', (route) => route.fulfill({ json: { csrfToken: 'fixture-csrf', googleClientId: null, user } }));
}

test('owner history opens the verified printer and replay is presentation only', async ({ page }) => {
  const financialWrites: string[] = [];
  let documentReads = 0;
  page.on('request', (request) => {
    if (request.url().includes('/api/v1/orders/') && request.method() !== 'GET') financialWrites.push(request.method());
  });
  await session(page);
  await page.route('**/api/v1/orders/', (route) => route.fulfill({ json: { orders: [order], count: 1 } }));
  let paid = false;
  await page.route('**/api/v1/orders/' + financialOrder + '/', (route) => route.fulfill({
    json: { order: paid ? order : { ...order, status: 'pending_payment', paidAt: null } },
  }));
  await page.route('**/api/v1/orders/' + financialOrder + '/payments/**', (route) => route.fulfill({ json: { payments: [], nextOffset: null } }));
  await page.route(documentsAPI, (route) => { documentReads += 1; return route.fulfill({ json: financialDocuments }); });
  await page.goto('/account/orders');
  await page.getByRole('link', { name: /Silver ORD/ }).click();
  await expect(page.getByRole('button', { name: 'Submit payment claim' })).toBeVisible();
  await expect(page.locator('.receipt-printer')).toHaveCount(0);
  expect(documentReads).toBe(0);
  paid = true;
  await page.getByRole('button', { name: 'Refresh status' }).click();
  const receipt = page.getByRole('article', { name: 'Verified payment receipt' });
  await expect(receipt).toContainText(financialDocuments.receipt.reference);
  await expect(receipt).toContainText('••••8X42');
  await expect(receipt).toHaveCSS('animation-name', 'financial-paper-feed');
  await expect(page.getByRole('link', { name: /Digital Athlete Pass/ })).toBeVisible();
  expect(documentReads).toBe(1);

  const replay = page.getByRole('button', { name: 'Replay receipt animation' });
  await replay.focus(); await page.keyboard.press('Enter');
  await expect(replay).toBeFocused();
  await expect(receipt).toContainText(demoNotice);
  expect(documentReads).toBe(1);
  await page.getByRole('link', { name: 'View invoice and receipt' }).click();
  await expect(receipt).toHaveCSS('animation-name', 'none');
  await page.reload();
  await expect(receipt).toContainText(financialDocuments.receipt.reference);
  expect(financialWrites).toEqual([]);
  expect(documentReads).toBe(3);
});

test('invoice and receipt print as separate A4 documents with preserved totals and no controls', async ({ page }) => {
  await page.addInitScript(() => {
    const prints: string[] = [];
    Object.defineProperty(window, 'print', { value: () => prints.push(document.querySelector('[data-printable]')?.className ?? '') });
    Object.defineProperty(window, 'printedDocuments', { value: prints });
  });
  await session(page);
  await page.route(documentsAPI, (route) => route.fulfill({ json: financialDocuments }));
  await page.goto(documentsPath + '?view=invoice');
  const invoice = page.getByRole('article', { name: 'Demonstration invoice' });
  await expect(invoice).toContainText('athlete@example.test');
  await expect(invoice).toContainText('Synthetic tax component');
  await expect(invoice).toContainText('₹500');
  await expect(invoice).toContainText('₹9,999');
  await expect(invoice).toContainText(demoNotice);
  await expect(invoice.getByText(disclosure)).toHaveCount(2);
  await page.getByRole('button', { name: 'Print invoice' }).click();
  await expect(page.getByText(/Choose Save as PDF/)).toBeVisible();
  await page.emulateMedia({ media: 'print' });
  await expect(page.locator('.site-header')).toBeHidden();
  await expect(page.getByRole('button', { name: 'Print invoice' })).toBeHidden();
  await expect(invoice).toHaveCSS('color', 'rgb(0, 0, 0)');
  await expect(invoice).toBeVisible();
  const invoicePdf = (await page.pdf({ preferCSSPageSize: true })).toString('latin1');
  expect(invoicePdf).toMatch(/\/MediaBox\s*\[0 0 59[45](?:\.\d+)? 84[12](?:\.\d+)?\]/);
  expect(invoicePdf).toMatch(/\/Count 1\b/);

  await page.emulateMedia({ media: 'screen' });
  await page.getByRole('link', { name: 'Receipt', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toBeFocused();
  await page.getByRole('button', { name: 'Print receipt' }).click();
  const receipts = await page.evaluate(() => (window as Window & { printedDocuments?: string[] }).printedDocuments);
  expect(receipts).toEqual(['financial-paper financial-invoice', 'financial-paper financial-receipt']);
  await page.emulateMedia({ media: 'print' });
  await expect(page.locator('.receipt-printer')).toBeHidden();
  await expect(page.getByRole('article', { name: 'Verified payment receipt' })).toContainText(demoNotice);
  await expect(page.getByRole('article', { name: 'Demonstration invoice' })).toHaveCount(0);
  const receiptPdf = (await page.pdf({ preferCSSPageSize: true })).toString('latin1');
  expect(receiptPdf).toMatch(/\/MediaBox\s*\[0 0 59[45](?:\.\d+)? 84[12](?:\.\d+)?\]/);
  expect(receiptPdf).toMatch(/\/Count 1\b/);
});

test('terminal and unauthorized documents stay unavailable and expired sessions preserve the return route', async ({ page }) => {
  for (const status of ['pending_payment', 'cancelled', 'expired']) {
    await session(page);
    await page.route(documentsAPI, (route) => route.fulfill({ status: 404, json: { code: 'receipt_not_found', message: 'Financial documents are unavailable.' } }));
    await page.route('**/api/v1/orders/' + financialOrder + '/', (route) => route.fulfill({ json: { order: { ...order, status, paidAt: null } } }));
    await page.route('**/api/v1/orders/' + financialOrder + '/payments/**', (route) => route.fulfill({ json: { payments: [], nextOffset: null } }));
    await page.goto(orderPath);
    await expect(page.locator(`[data-state="${status}"]`)).toBeVisible();
    await expect(page.getByRole('link', { name: 'View invoice and receipt' })).toHaveCount(0);
    await page.goto(documentsPath);
    await expect(page.getByText('Issued financial documents are unavailable for this order.')).toBeVisible();
    await expect(page.locator('.receipt-printer')).toHaveCount(0);
  }
  await page.route(documentsAPI, (route) => route.fulfill({ status: 503, json: { code: 'identity_unavailable', message: 'Temporarily unavailable.' } }));
  await page.goto(documentsPath + '?view=invoice');
  await expect(page.getByRole('alert')).toHaveText('Temporarily unavailable.');
  await page.route(documentsAPI, (route) => route.fulfill({ json: { ...financialDocuments, snapshot: {
    ...financialDocuments.snapshot, orderReference: 'ORD-' + 'A'.repeat(30),
  } } }));
  await page.getByRole('button', { name: 'Refresh' }).click();
  await expect(page.getByRole('alert')).toHaveText('The issued documents could not be read.');
  await session(page, null);
  await page.reload();
  await expect(page.getByRole('link', { name: 'Sign in' }).last()).toHaveAttribute('href', '/login?next=' + encodeURIComponent(documentsPath + '?view=invoice'));
});

test('documents fit all eight widths and support light, dark, system and reduced motion', async ({ page }) => {
  await session(page);
  await page.route(documentsAPI, (route) => route.fulfill({ json: financialDocuments }));
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto(documentsPath);
  for (const kind of ['Receipt', 'Invoice']) {
    await page.getByRole('link', { name: kind, exact: true }).click();
    for (const theme of ['dark', 'light', 'system']) {
      await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
      for (const width of [1920, 1440, 1280, 1024, 768, 390, 360, 320]) {
        await page.setViewportSize({ width, height: 900 });
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
        await expect(page.getByText(demoNotice)).toBeVisible();
      }
      if (theme !== 'system') {
        const axe = await new AxeBuilder({ page }).include('.financial-page').withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze();
        expect(axe.violations.map(({ id }) => id)).toEqual([]);
      }
    }
    if (kind === 'Receipt') {
      await expect(page.getByRole('button', { name: 'Replay receipt animation' })).toBeHidden();
      await expect(page.locator('.financial-receipt')).toHaveCSS('animation-name', 'none');
    }
  }
});
