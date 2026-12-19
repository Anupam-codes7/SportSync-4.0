import { randomUUID } from 'node:crypto';
import { readdir, readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('the homepage exposes every published sport and adapts its motion and layout', async ({ page, request }) => {
  const { sports } = await (await request.get('/api/v1/sports/')).json();
  await page.goto('/');
  const guide = page.locator('#home-sports');
  await guide.scrollIntoViewIfNeeded();
  await expect(guide.getByRole('heading', { name: 'Find your game.' })).toBeVisible();
  await expect(guide.getByText(`Explore ${sports.length} published sports by discipline.`)).toBeVisible();
  const carousel = guide.getByRole('region', { name: 'Published sports carousel' });
  await expect(carousel.locator('[data-cc-index]')).toHaveCount(sports.length);
  const artwork = await carousel.locator('.circular-carousel__photo').evaluateAll((images) => [...new Set(images.map((img) => img.getAttribute('src')))]);
  expect(new Set(artwork).size).toBe(sports.length);
  await Promise.all(artwork.map(async (url) => expect((await request.get(url!)).ok(), url!).toBeTruthy()));
  await guide.getByRole('button', { name: 'Next sports' }).click();
  await expect(guide.getByLabel('Preview sport')).toHaveValue('kabaddi');
  await carousel.press('ArrowRight');
  await expect(guide.getByRole('heading', { name: 'Badminton', exact: true })).toBeVisible();
  await guide.getByRole('group', { name: 'Discipline' }).getByRole('button', { name: 'Aquatics' }).click();
  await expect(guide.getByLabel('Preview sport').locator('option')).toHaveCount(sports.filter((sport: { category: string }) => sport.category === 'Aquatics').length);
  await guide.getByRole('button', { name: 'All disciplines' }).click();
  const feature = page.locator('.participation-gear');
  await feature.scrollIntoViewIfNeeded();
  await expect.poll(async () => {
    await feature.hover({ position: { x: 30, y: 35 } });
    const box = (await feature.boundingBox())!;
    await page.mouse.move(box.x + 40, box.y + 40);
    return page.locator('.public-pointer').isVisible();
  }).toBe(true);
  await expect(page.locator('.public-pointer')).toBeVisible();
  await expect(feature).toHaveAttribute('data-lit', '');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(page.locator('.public-pointer')).toBeHidden();

  for (const width of [1920, 1440, 1280, 1024, 768, 390, 360, 320]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `homepage at ${width}`).toBeLessThanOrEqual(width);
    const menu = page.getByRole('button', { name: 'Menu', exact: true });
    if (await menu.isVisible()) await menu.click();
    for (const name of ['Sign in', 'Sign up']) await expect(page.locator('.site-identity').getByRole('link', { name, exact: true })).toBeVisible();
    if (await menu.isVisible()) await menu.click();
  }
  for (const theme of ['dark', 'light', 'system']) {
    await page.emulateMedia({ colorScheme: 'light' });
    await page.getByLabel('Colour theme').selectOption(theme);
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme === 'dark' ? 'dark' : 'light');
    const audit = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(audit.violations.map(({ id, nodes }) => [id, nodes.map(({ target }) => target)]), theme).toEqual([]);
  }
});

test('homepage journeys expose live availability and public capability previews without writes', async ({ page }) => {
  const writes: string[] = [];
  page.on('request', (request) => {
    if (request.url().includes('/api/') && !['GET', 'HEAD'].includes(request.method())) writes.push(request.url());
  });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  const ecosystem = page.locator('#home-ecosystem');
  await ecosystem.getByRole('button', { name: 'Learn', exact: true }).press('Enter');
  await expect(ecosystem.getByRole('button', { name: 'Learn', pressed: true })).toBeVisible();
  await expect(ecosystem.getByRole('link', { name: 'View progress' })).toHaveAttribute('href', '/account/progress');

  const arena = page.locator('#home-arenas');
  await arena.getByRole('button', { name: 'Pools', exact: true }).click();
  const booking = arena.getByRole('link', { name: 'Open real booking' });
  await expect(booking).toHaveAttribute('href', /\/venues\/[^/]+\/facilities\/[^/]+\/book\?date=/);
  const availability = page.waitForResponse((response) => response.url().includes('/booking-availability/?date='));
  await arena.getByRole('button', { name: 'Check a slot' }).click();
  expect((await availability).ok()).toBe(true);
  await expect(arena.getByText(/currently bookable|No bookable start times/)).toBeVisible();
  const date = arena.getByLabel(/Booking date/);
  const today = (await date.getAttribute('min'))!;
  const changed = page.waitForResponse((response) => new URL(response.url()).searchParams.get('date') === today
    && response.url().includes('/booking-availability/'));
  await date.fill(today);
  expect((await changed).ok()).toBe(true);
  await expect(booking).toHaveAttribute('href', new RegExp('date=' + today + '$'));
  const times = arena.getByRole('group', { name: 'Choose a time for the preview' });
  const selectedTime = await times.isVisible() ? await times.getByRole('button').first().innerText() : undefined;
  if (selectedTime) await times.getByRole('button').first().press('Enter');
  await arena.getByRole('button', { name: 'Review & confirm' }).click();
  if (selectedTime) await expect(arena.getByText(selectedTime, { exact: false })).toBeVisible();
  await expect(arena.getByText(/This preview creates no reservation/)).toBeVisible();

  const membership = page.locator('#home-memberships');
  await expect(membership.getByRole('link', { name: 'Open Athlete Pass' })).toHaveAttribute('href', '/account?section=memberships');
  await membership.getByRole('button', { name: 'Reveal benefits' }).press('Enter');
  await expect(membership.getByText('Present your Athlete Pass for venue staff to verify.')).toBeVisible();
  const operations = page.locator('#home-business');
  await operations.getByRole('button', { name: 'Membership & finance' }).click();
  await expect(operations.getByText('Recording and verification')).toBeVisible();
  expect(writes).toEqual([]);
});

test('a fresh member completes email signup and signs in using the isolated mailbox', async ({ page }) => {
  test.skip(process.env.SPORTSYNC_PREMIUM_MAILBOX !== '1', 'Requires write access to the isolated development mailbox.');
  const mailbox = resolve('../.runtime/identity-mail');
  const previous = new Set(await readdir(mailbox));
  const email = `signup+${randomUUID()}@browser.sportsync.test`;
  const password = `Local test 9!${randomUUID()}`;
  await page.goto('/');
  await page.locator('.site-identity').getByRole('link', { name: 'Sign up' }).click();
  await expect(page.getByText(/development mailbox/i)).toBeVisible();
  await page.getByLabel('Email address').fill(email);
  await page.getByRole('button', { name: 'Send verification link' }).click();
  await expect(page.getByText(/eligible messages/)).toBeVisible();
  let link: URL | undefined;
  for (const name of await readdir(mailbox)) {
    if (previous.has(name)) continue;
    const message = (await readFile(resolve(mailbox, name), 'utf8')).replace(/=\r?\n/g, '').replace(/=3D/g, '=');
    const proof = message.includes(email) && message.match(/https?:\/\/\S+\/verify-email#token=[\w-]+/);
    if (proof) link = new URL(proof[0]);
  }
  expect(Boolean(link), 'Matching proof written to the local mailbox').toBeTruthy();
  await page.goto(link!.pathname + link!.hash);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Verify email' }).click();
  await expect(page.getByText('Your email has been verified.')).toBeVisible();
  await page.getByRole('link', { name: 'Continue to sign in' }).click();
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Your account', level: 1 })).toBeVisible();
  await page.goto('/');
  await expect(page.locator('.site-identity').getByRole('link', { name: 'Account' })).toBeVisible();
  await page.locator('.site-identity').getByRole('button', { name: 'Sign out' }).click();
  await expect(page.locator('.site-identity').getByRole('link', { name: 'Sign up' })).toBeVisible();
});
