import { expect, test } from '@playwright/test';
import fixture from '../../docs/fixtures/identity-api.json' with { type: 'json' };

test('the application restores bearer access, refreshes an expired token and clears it on logout', async ({ page }) => {
  let signedIn = true;
  let rotations = 0;
  const credentials: (string | null)[] = [];
  await page.route('**/api/v1/auth/session/', route => route.fulfill({
    json: signedIn ? { ...fixture.customerSession, jwtActive: true }
      : { ...fixture.anonymousSession, user: null },
  }));
  await page.route('**/api/v1/auth/profile/', route => route.fulfill({ json: { user: fixture.customerSession.user } }));
  await page.route('**/api/auth/token/refresh/', async route => {
    expect(route.request().method()).toBe('POST');
    expect(route.request().headers()['x-csrftoken']).toBe(fixture.customerSession.csrfToken);
    expect(route.request().postDataJSON()).toEqual({});
    await route.fulfill({ json: { accessToken: 'fixture-access-' + ++rotations } });
  });
  await page.route('**/api/v1/dashboard/**', async route => {
    const access = route.request().headers().authorization ?? null;
    credentials.push(access);
    if (access === 'Bearer fixture-access-1') {
      return route.fulfill({ status: 401, json: { code: 'invalid_access', message: 'Expired' } });
    }
    return route.fulfill({ json: { role: 'customer', label: 'Customer', venue: '', venueName: '',
      roles: [['customer', 'Customer']], venues: [], metrics: [], panels: [], links: [] } });
  });
  await page.route('**/api/v1/auth/logout/', async route => {
    signedIn = false;
    await route.fulfill({ status: 204 });
  });
  await page.goto('/account');
  await expect.poll(() => credentials).toEqual(['Bearer fixture-access-1', 'Bearer fixture-access-2']);
  await page.reload();
  await expect.poll(() => credentials.at(-1)).toBe('Bearer fixture-access-3');
  expect(await page.evaluate(() =>
    JSON.stringify(Object.values(localStorage)) + JSON.stringify(Object.values(sessionStorage))
  )).not.toContain('fixture-access');
  await page.getByRole('button', { name: 'Sign out', exact: true }).first().click();
  await expect(page).toHaveURL(/\/login/);
  expect(rotations).toBe(3);
});
