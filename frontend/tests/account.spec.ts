import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import fixture from '../../docs/fixtures/identity-api.json' with { type: 'json' };

test('account honors profile failures, editable fields and an expired session', async ({ page }) => {
  let user = { ...fixture.customerSession.user };
  let unavailable = true;
  let signedIn = true;
  await page.route('**/api/v1/auth/**', async (route) => {
    const request = route.request();
    if (request.url().endsWith('/session/')) {
      return route.fulfill({ json: { ...fixture.customerSession, user: signedIn ? user : null } });
    }
    if (unavailable) return route.fulfill({ status: 503, json: { code: 'unavailable', message: 'Profile temporarily unavailable.' } });
    if (!signedIn) return route.fulfill({ status: 401, json: { code: 'authentication_required', message: 'Sign in again.' } });
    if (request.method() === 'PATCH') {
      expect(request.headers()['x-csrftoken']).toBe(fixture.customerSession.csrfToken);
      expect(request.postDataJSON()).toEqual({ firstName: 'Riya', lastName: user.lastName });
      user = { ...user, firstName: 'Riya' };
    }
    return route.fulfill({ json: { user } });
  });
  await page.goto('/account');
  await expect(page.getByRole('alert')).toHaveText('Profile temporarily unavailable.');
  unavailable = false;
  await page.getByRole('button', { name: 'Retry' }).click();
  await expect(page.getByRole('heading', { name: /Welcome, Asha/ })).toBeVisible();
  await page.getByRole('link', { name: 'Edit profile' }).click();
  await page.getByLabel('First name').fill('Riya');
  await expect(page.getByText(user.email, { exact: true }).last()).toBeVisible();
  await page.getByRole('button', { name: 'Save profile' }).click();
  await expect(page.getByRole('status')).toHaveText('Profile updated.');
  signedIn = false;
  await page.getByRole('button', { name: 'Save profile' }).click();
  await expect(page).toHaveURL(/\/login\?next=%2Faccount%3Fsection%3Dprofile$/);
  await page.goto('/account');
  await expect(page).toHaveURL(/\/login\?next=%2Faccount$/);
});

test('security sends explicit Google link and unlink, then adds a password from a scrubbed mailbox link', async ({ page }) => {
  let user = { ...fixture.customerSession.user };
  let csrf = 'first-csrf';
  let fresh = false;
  const requests: string[] = [];
  await page.route('https://accounts.google.com/gsi/client', (route) => route.fulfill({
    contentType: 'application/javascript',
    body: `window.google={accounts:{id:{
      initialize(options){window.fixtureGis=options},
      renderButton(host){const button=document.createElement('button');button.type='button';button.textContent='Fixture Google callback';
      button.onclick=()=>window.fixtureGis.callback({credential:'fixture-credential'});host.append(button)}
    }}};`,
  }));
  await page.route('**/api/v1/auth/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace('/api/v1/auth/', '');
    if (path === 'session/') return route.fulfill({ json: { ...fixture.googleBootstrap, user, csrfToken: csrf } });
    if (path === 'profile/') return route.fulfill({ json: { user } });
    expect(request.headers()['x-csrftoken']).toBe(csrf);
    requests.push(path);
    const body = request.postDataJSON();
    if (path === 'reauthenticate/') {
      expect(body).toEqual({ password: 'fixture-password' });
      fresh = true;
    } else if (path === 'google/challenge/') {
      if (body.intent === 'link') expect(fresh).toBe(true);
      else expect(body.intent).toBe('add_password');
      return route.fulfill({ json: fixture.googleChallenge });
    } else if (path === 'google/link/' || path === 'google/unlink/') {
      expect(fresh).toBe(true);
      expect(body).toEqual(path === 'google/link/' ? { credential: 'fixture-credential', confirm: true } : {});
      user = { ...user, googleLinked: path === 'google/link/' };
      fresh = false;
      csrf = path;
    } else if (path === 'password/add/start/') {
      expect(body).toEqual({ credential: 'fixture-credential' });
      return route.fulfill({ status: 202 });
    } else if (path === 'password/add/complete/') {
      expect(body).toEqual({ token: 'fixture-mailbox', newPassword: 'fixture-new-password' });
    } else throw new Error('Unexpected identity endpoint');
    return route.fulfill({ status: 204 });
  });
  await page.goto('/account?section=security');
  await page.getByRole('button', { name: 'Connect Google', exact: true }).click();
  expect(requests).toEqual([]);
  await page.getByLabel('Current password').fill('fixture-password');
  await page.getByRole('button', { name: 'Confirm password' }).click();
  await page.getByRole('button', { name: 'Fixture Google callback' }).click();
  await expect(page.getByText('Google account connected.')).toBeVisible();
  await page.getByRole('button', { name: 'Disconnect Google', exact: true }).click();
  await page.getByLabel('Current password').fill('fixture-password');
  await page.getByRole('button', { name: 'Confirm and disconnect Google' }).click();
  await expect(page.getByText('Google account disconnected.')).toBeVisible();
  user = { ...user, googleLinked: true };
  await page.reload();
  await page.getByRole('button', { name: 'Set up a password' }).click();
  await page.getByRole('button', { name: 'Fixture Google callback' }).click();
  await expect(page.getByText('Check your inbox for a password setup link.')).toBeVisible();
  await page.goto('/account#passwordToken=fixture-mailbox');
  await expect(page).toHaveURL(/\/account$/);
  await page.getByLabel('New password').fill('fixture-new-password');
  await page.getByRole('button', { name: 'Add password' }).click();
  await expect(page.getByText(/Password added/)).toBeVisible();
});

test('dashboard fits eight widths and has keyboard navigation, reduced motion and theme contrast', async ({ page }) => {
  await page.route('**/api/v1/auth/**', (route) => route.fulfill({
    json: route.request().url().endsWith('/session/') ? fixture.customerSession : { user: fixture.customerSession.user },
  }));
  await page.route('**/api/v1/dashboard/**', (route) => route.fulfill({ json: {
    role: 'customer', label: 'Customer', venue: '', venueName: '', roles: [['customer', 'Customer']], venues: [],
    metrics: [{ label: 'Current memberships', value: 0 }],
    links: [{ title: 'Upcoming reservations', path: '/account?section=reservations&period=upcoming' }],
    panels: [{ title: 'Facility reservations', rows: [], empty: 'No upcoming or in-progress bookings.',
      action: { title: 'Browse booking history', path: '/account?section=reservations' } }],
  } }));
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/account');
  await expect(page.getByRole('heading', { name: /Welcome, Asha/ })).toBeFocused();
  await expect(page.getByText('No upcoming or in-progress bookings.')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Upcoming reservations' }))
    .toHaveAttribute('href', '/account?section=reservations&period=upcoming');
  await expect(page.locator('.account-card').first()).toHaveCSS('animation-name', 'none');
  for (const theme of ['dark', 'light', 'system']) {
    await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
    for (const width of [320, 360, 390, 768, 1024, 1280, 1440, 1920]) {
      await page.setViewportSize({ width, height: 850 });
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    }
    if (theme !== 'system') {
      await page.setViewportSize({ width: 390, height: 850 });
      expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()).violations).toEqual([]);
    }
  }
  const navigation = page.getByRole('navigation', { name: 'Account navigation' });
  await navigation.getByRole('link', { name: 'Profile' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Profile' })).toBeFocused();
  await expect(navigation.getByRole('link', { name: 'Profile' })).toHaveAttribute('aria-current', 'page');
});
