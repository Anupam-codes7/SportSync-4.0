import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import fixture from '../../docs/fixtures/identity-api.json' with { type: 'json' };

test('registration resends only to the address already submitted', async ({ page }) => {
  const requests: string[] = [];
  await page.route('**/api/v1/auth/**', (route) => {
    if (route.request().method() === 'GET') return route.fulfill({ json: fixture.anonymousSession });
    requests.push(new URL(route.request().url()).pathname);
    return route.fulfill({ status: 202 });
  });
  await page.goto('/register');
  const email = page.getByLabel('Email address');
  const submit = page.getByRole('button', { name: 'Send verification link' });
  await email.fill('typo@example.test');
  await submit.click();
  await expect(page.getByText(/check your inbox/i)).toBeVisible();
  await submit.click();
  await expect.poll(() => requests.length).toBe(2);
  await email.fill('correct@example.test');
  await submit.click();
  await expect.poll(() => requests).toEqual([
    '/api/v1/auth/register/', '/api/v1/auth/email/resend/', '/api/v1/auth/register/',
  ]);
});

test('email forms use the documented contracts, scrub proof fragments and keep stale CSRF failures explicit', async ({ page }) => {
  const writes: { path: string; body: Record<string, unknown>; csrf: string | undefined }[] = [];
  let token = 'first-csrf';
  await page.route('**/api/v1/auth/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace('/api/v1/auth/', '');
    if (request.method() === 'GET') return route.fulfill({ json: { ...fixture.anonymousSession, csrfToken: token } });
    writes.push({ path, body: request.postDataJSON(), csrf: request.headers()['x-csrftoken'] });
    if (path === 'register/') {
      token = 'new-csrf';
      return route.fulfill({ status: 403, json: fixture.csrfFailure.body });
    }
    return route.fulfill({ status: path === 'email/resend/' || path === 'password/forgot/' ? 202 : 204 });
  });
  await page.goto('/register');
  await page.getByLabel('Email address').fill('customer@example.test');
  await page.getByRole('button', { name: 'Send verification link' }).click();
  await expect(page.getByRole('alert')).toBeFocused();
  await expect(page.getByRole('alert')).toContainText('Refresh your session');
  expect(writes).toEqual([{ path: 'register/', body: { email: 'customer@example.test' }, csrf: 'first-csrf' }]);

  await page.goto('/verify-email');
  await page.getByLabel('Email address').fill('customer@example.test');
  await page.getByRole('button', { name: 'Resend verification link' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'If the address is eligible' })).toBeVisible();
  expect(writes.at(-1)).toEqual({ path: 'email/resend/', body: { email: 'customer@example.test' }, csrf: 'new-csrf' });
  await page.goto('/verify-email#token=synthetic-mail-proof');
  await expect(page).toHaveURL(/\/verify-email$/);
  await page.getByLabel('Password', { exact: true }).fill('Example-fixture-password');
  await page.getByRole('button', { name: 'Show password' }).click();
  await expect(page.getByLabel('Password', { exact: true })).toHaveAttribute('type', 'text');
  await page.getByRole('button', { name: 'Hide password' }).click();
  await page.getByRole('button', { name: 'Verify email' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Your email has been verified.' })).toBeFocused();
  expect(writes.at(-1)?.body).toEqual({ token: 'synthetic-mail-proof', password: 'Example-fixture-password', firstName: '', lastName: '' });

  await page.goto('/reset-password#uid=101&token=synthetic-reset-proof');
  await expect(page).toHaveURL(/\/reset-password$/);
  await page.getByLabel('New password').fill('New-fixture-password');
  await page.getByRole('button', { name: 'Update password' }).click();
  await expect(page.getByText('Your password has been updated.')).toBeVisible();
  expect(writes.at(-1)?.body).toEqual({ uid: '101', token: 'synthetic-reset-proof', newPassword: 'New-fixture-password' });
});

test('configured GIS callback follows third-party verification and a backend session through reload and logout', async ({ page }) => {
  let session = fixture.googleBootstrap as typeof fixture.googleBootstrap | typeof fixture.googleSession;
  // Only the test substitutes the external GIS script. The route uses the official loader.
  await page.route('https://accounts.google.com/gsi/client', (route) => route.fulfill({
    contentType: 'application/javascript',
    body: `window.google={accounts:{id:{
      initialize(options){window.fixtureGis=options},
      renderButton(host){const button=document.createElement('button');button.type='button';button.textContent='Fixture Google callback';
      button.onclick=()=>window.fixtureGis.callback({credential:'fixture-credential'});host.append(button)}
    }}};`,
  }));
  await page.route('**/api/v1/auth/**', async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/session/')) return route.fulfill({ json: session });
    if (path.endsWith('/profile/')) return route.fulfill({ json: { user: session.user } });
    const body = route.request().postDataJSON();
    if (path.endsWith('/challenge/')) {
      expect(['sign_in', 'verify_email']).toContain(body.intent);
      return route.fulfill({ json: fixture.googleChallenge });
    }
    if (path.endsWith('/sign-in/')) {
      expect(body).toEqual({ credential: 'fixture-credential' });
      return route.fulfill({ status: 202, json: fixture.googleVerificationRequired.body });
    }
    if (path.endsWith('/verify-email/')) {
      expect(body).toEqual({ token: 'fixture-google-proof', credential: 'fixture-credential' });
      session = fixture.googleSession;
      return route.fulfill({ json: session });
    }
    expect(path).toMatch(/\/logout\/$/);
    expect(route.request().headers()['x-csrftoken']).toBe(fixture.googleSession.csrfToken);
    session = fixture.googleBootstrap;
    return route.fulfill({ status: 204 });
  });
  await page.goto('/login?next=https%3A%2F%2Fexample.test');
  await page.getByRole('button', { name: 'Fixture Google callback' }).click();
  await expect(page.getByText(/choose the same Google account/)).toBeVisible();
  await page.goto('/verify-email?next=%2F%2Fexample.test#token=fixture-google-proof&method=google');
  await expect(page).toHaveURL(/\/verify-email\?next=%2F%2Fexample.test$/);
  await page.getByRole('button', { name: 'Fixture Google callback' }).click();
  await expect(page).toHaveURL(/\/account$/);
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Your account' })).toBeVisible();
  await page.getByRole('link', { name: 'Explore Sports' }).click();
  await expect(page.getByRole('link', { name: 'Account', exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Account', exact: true }).click();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page).toHaveURL(/\/login/);
});

test('auth and public navigation fit the supported widths with keyboard and reduced-motion affordances', async ({ page }) => {
  await page.route('**/api/v1/auth/session/', (route) => route.fulfill({ json: fixture.anonymousSession }));
  await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'dark' });
  await page.goto('/login');
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Email address')).toBeFocused();
  await expect(page.locator('.auth-slogan span').first()).toHaveCSS('animation-name', 'none');
  for (const theme of ['dark', 'light', 'system']) {
    await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
    for (const width of [320, 360, 390, 768, 1024, 1280, 1440, 1920]) {
      await page.setViewportSize({ width, height: 850 });
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    }
    if (theme !== 'system') {
      await page.setViewportSize({ width: 390, height: 850 });
      const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
      expect(results.violations).toEqual([]);
    }
  }
  await page.setViewportSize({ width: 320, height: 720 });
  await page.goto('/');
  await page.getByRole('button', { name: 'Menu', exact: true }).press('Enter');
  await expect(page.getByRole('link', { name: 'Sign in', exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
});

test('malformed identity data and unavailable GIS leave a usable password sign-in', async ({ page }) => {
  let bootstraps = 0;
  await page.route('https://accounts.google.com/gsi/client', (route) => route.abort());
  await page.route('**/api/v1/auth/**', (route) => {
    const request = route.request();
    if (request.url().endsWith('/session/')) {
      return route.fulfill({ json: ++bootstraps === 1 ? { user: [] } : fixture.googleBootstrap });
    }
    if (request.url().endsWith('/login/')) return route.fulfill({ json: fixture.customerSession });
    return route.fulfill({ json: { user: fixture.customerSession.user } });
  });
  await page.goto('/login?next=%2F%5Cexample.test');
  await expect(page.getByRole('alert')).toContainText('Account services are temporarily unavailable');
  await page.getByRole('button', { name: 'Retry session check' }).click();
  await expect(page.getByText('Google Sign-In could not load.')).toBeVisible();
  await page.getByLabel('Email address').fill('customer@example.test');
  await page.getByLabel('Password', { exact: true }).fill('fixture-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(/\/account$/);
  await expect(page.getByRole('heading', { name: /Welcome, Asha/ })).toBeVisible();
});
