import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import fixture from '../../docs/fixtures/identity-api.json' with { type: 'json' };

const initialPass = {
  reference: 'PASS-0123456789ABCDEF0123456789ABCD',
  status: 'active',
  isValid: true,
  token: '1111111111222222222233333333334444444444',
  tokenPreview: '...444444',
  subscriptionReference: 'SUB-0123456789ABCDEF0123456789ABCD',
  athlete: { name: 'Asha Rao' },
  plan: {
    slug: 'platinum',
    version: 1,
    name: 'Platinum',
    tier: 'All-Access',
    appearance: 'velocity-blue',
  },
  scope: { type: 'global', venue: null },
  validFrom: '2026-12-01T00:00:00Z',
  validUntil: '2027-01-01T00:00:00Z',
  issuedAt: '2026-12-01T00:05:00Z',
  verificationCount: 3,
  lastVerifiedAt: '2026-12-10T09:30:00Z',
  benefits: [],
};

const sampleSubscriptions = [
  {
    reference: 'SUB-0123456789ABCDEF0123456789ABCD',
    status: 'active',
    isActive: true,
    interval: 'monthly',
    currency: 'INR',
    agreedAmountMinor: 349975,
    startsAt: '2026-12-01T00:00:00Z',
    endsAt: '2027-01-01T00:00:00Z',
    cancelledAt: null,
    cancellationReason: '',
    suspendedAt: null,
    suspensionReason: '',
    plan: { slug: 'platinum', version: 1, name: 'Platinum', tier: 'All-Access' },
    scope: { type: 'global', venue: null },
    benefits: [],
  },
];

test('athlete views Depth Card pass, rotates pass credential with CSRF, and inspects subscriptions', async ({ page }) => {
  const user = { ...fixture.customerSession.user, firstName: 'Asha', lastName: 'Rao' };
  let activePass = { ...initialPass };

  await page.route('**/api/v1/auth/**', async (route) => {
    const url = route.request().url();
    if (url.endsWith('/session/')) {
      return route.fulfill({ json: { ...fixture.customerSession, user } });
    }
    return route.fulfill({ json: { user } });
  });

  await page.route('**/api/v1/subscriptions/**', async (route) => {
    return route.fulfill({ json: { subscriptions: [
      { ...sampleSubscriptions[0], reference: 'SUB-SCHEDULED', status: 'scheduled', isActive: false,
        startsAt: '2027-01-01T00:00:00Z', endsAt: '2027-02-01T00:00:00Z', timeZone: 'Asia/Kolkata' },
      ...sampleSubscriptions,
    ], count: 2 } });
  });
  await page.route('**/api/v1/dashboard/**', (route) => route.fulfill({ json: {
    role: 'customer', label: 'Customer', venue: '', venueName: '', roles: [['customer', 'Customer']],
    venues: [], metrics: [], panels: [], links: [{ title: 'Memberships & pass', path: '/account?section=memberships' }],
  } }));

  await page.route('**/api/v1/passes/**', async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    if (pathname === '/api/v1/passes/current/') {
      return route.fulfill({ json: { pass: activePass, hasActivePass: true } });
    }
    if (pathname === `/api/v1/passes/${initialPass.reference}/rotate/` && request.method() === 'POST') {
      expect(request.headers()['x-csrftoken']).toBe(fixture.customerSession.csrfToken);
      activePass = {
        ...activePass,
        reference: 'PASS-FEDCBA9876543210FEDCBA9876543210',
        token: '9999999999888888888877777777776666666666',
        tokenPreview: '...666666',
      };
      return route.fulfill({ json: { pass: activePass } });
    }
    throw new Error(`Unexpected pass endpoint: ${pathname}`);
  });

  await page.goto('/account');
  await page.getByRole('link', { name: 'Memberships & pass' }).click();
  await expect(page).toHaveURL(/\/account\?section=memberships$/);

  await expect(page.getByRole('heading', { name: 'Platinum', level: 2 })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Copy verification token' })).toBeVisible();
  await expect(page.getByText('scheduled', { exact: true })).toBeVisible();
  await expect(page.getByText(/3,499\.75/)).toHaveCount(2);
  await expect(page.getByText('PASS-0123456789ABCDEF0123456789ABCD')).toBeVisible();
  await expect(page.getByText('1111111111222222222233333333334444444444')).toBeVisible();
  await expect(page.getByText('SUB-0123456789ABCDEF0123456789ABCD')).toBeVisible();

  await page.getByRole('button', { name: 'Rotate pass code' }).click();
  await expect(page.getByRole('status')).toHaveText('Pass code rotated. Your previous pass token was immediately revoked.');
  await expect(page.getByText('PASS-FEDCBA9876543210FEDCBA9876543210')).toBeVisible();
  await expect(page.getByText('9999999999888888888877777777776666666666')).toBeVisible();

  for (const viewport of [
    { width: 1280, height: 800 },
    { width: 390, height: 844 },
  ]) {
    await page.setViewportSize(viewport);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    expect(overflow).toBe(false);
    const axe = await new AxeBuilder({ page }).analyze();
    expect(axe.violations).toEqual([]);
  }
});

test('customer without active membership sees clear empty state and link to plans', async ({ page }) => {
  const user = { ...fixture.customerSession.user };
  await page.route('**/api/v1/auth/**', async (route) => {
    if (route.request().url().endsWith('/session/')) {
      return route.fulfill({ json: { ...fixture.customerSession, user } });
    }
    return route.fulfill({ json: { user } });
  });
  await page.route('**/api/v1/subscriptions/**', async (route) => {
    return route.fulfill({ json: { subscriptions: [], count: 0 } });
  });
  await page.route('**/api/v1/passes/current/', async (route) => {
    return route.fulfill({ json: { pass: null, hasActivePass: false } });
  });

  await page.goto('/account?section=memberships');
  await expect(page.getByRole('heading', { name: 'No active athlete pass', level: 2 })).toBeVisible();
  await expect(page.getByRole('link', { name: /Explore membership plans/ })).toHaveAttribute('href', '/memberships');
});

test('venue staff verifies athlete pass token with CSRF and renders valid and declined outcomes', async ({ page }) => {
  const staffUser = {
    ...fixture.customerSession.user,
    email: 'reception@example.test',
    venueRoles: [{ venueSlug: 'mumbai-arena', role: 'receptionist' }],
  };

  await page.route('**/api/v1/auth/**', async (route) => {
    if (route.request().url().endsWith('/session/')) {
      return route.fulfill({ json: { ...fixture.customerSession, user: staffUser } });
    }
    return route.fulfill({ json: { user: staffUser } });
  });

  await page.route('**/api/v1/passes/verify/', async (route) => {
    const request = route.request();
    expect(request.method()).toBe('POST');
    expect(request.headers()['x-csrftoken']).toBe(fixture.customerSession.csrfToken);
    const body = request.postDataJSON();
    if (body.token === initialPass.token) {
      return route.fulfill({
        json: {
          valid: true,
          reason: 'valid',
          message: 'Active membership verified for venue entry.',
          venue: { slug: 'mumbai-arena', name: 'Mumbai Arena' },
          pass: {
            reference: initialPass.reference,
            status: 'active',
            tokenPreview: initialPass.tokenPreview,
            athleteName: 'Asha Rao',
            plan: { slug: 'platinum', version: 1, name: 'Platinum', tier: 'All-Access' },
            scope: { type: 'global', venue: null },
            validUntil: '2027-01-01T00:00:00Z',
            verificationCount: 4,
            lastVerifiedAt: '2026-12-12T08:30:00Z',
          },
        },
      });
    }
    return route.fulfill({
      json: {
        valid: false,
        reason: 'pass_revoked',
        message: 'This athlete pass has been revoked or replaced by a newer code.',
        venue: { slug: 'mumbai-arena', name: 'Mumbai Arena' },
      },
    });
  });

  await page.goto('/account?section=memberships');
  await expect(page.getByRole('heading', { name: 'Venue pass verification', level: 2 })).toBeVisible();

  await page.getByLabel('Athlete pass token').fill(initialPass.token);
  await page.getByRole('button', { name: 'Verify pass' }).click();
  await expect(page.getByText('Verified for entry')).toBeVisible();
  await expect(page.getByText(/Asha Rao · Platinum/)).toBeVisible();

  await page.getByLabel('Athlete pass token').fill('revoked-token-0000');
  await page.getByRole('button', { name: 'Verify pass' }).click();
  await expect(page.getByText('Verification declined')).toBeVisible();
  await expect(page.getByText(/revoked or replaced/)).toBeVisible();
});
