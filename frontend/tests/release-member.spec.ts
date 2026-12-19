import { expect, test } from '@playwright/test';

const customer = process.env.SPORTSYNC_RELEASE_MEMBER;
const password = process.env.SPORTSYNC_RELEASE_MEMBER_PASSWORD;
const order = process.env.SPORTSYNC_RELEASE_MEMBER_ORDER;

test('live synthetic member resumes the pass workspace and inspects the original invoice', async ({ page }) => {
  test.skip(!customer || !password || !order, 'Requires an isolated verified-order member.');
  await page.goto('/account?section=memberships');
  await expect(page).toHaveURL(/\/login\?next=%2Faccount%3Fsection%3Dmemberships/);
  await page.getByLabel('Email').fill(customer!);
  await page.getByLabel('Password', { exact: true }).fill(password!);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL('/account?section=memberships');
  await expect(page.getByRole('heading', { name: 'Membership subscriptions' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Rotate pass code' })).toBeEnabled();
  await expect(page.getByRole('button', { name: 'Copy verification token' })).toBeVisible();
  await page.getByRole('navigation', { name: 'Account navigation' }).getByRole('link', { name: 'Overview', exact: true }).click();
  const active = page.locator('.operational-metrics .account-card').filter({ hasText: 'Active athlete passes' });
  await expect(active.locator('dd')).toHaveText('1');
  await page.getByRole('link', { name: 'My membership orders', exact: true }).click();
  await expect(page.getByText(order!, { exact: false }).first()).toBeVisible();
  await page.goto('/account/orders/' + order + '/documents?view=invoice');
  await expect(page.getByRole('article', { name: 'Demonstration invoice' })).toContainText(/demonstration document/i);
  const pdf = await page.pdf({ preferCSSPageSize: true });
  expect(pdf.subarray(0, 5).toString()).toBe('%PDF-');
  expect(pdf.length).toBeGreaterThan(1000);
  await page.goto('/account?section=security');
  await expect(page.getByRole('heading', { name: 'Security', exact: true })).toBeVisible();
});
