import { expect, test } from '@playwright/test';

test('navigation fits desktop and mobile and reveals The Track below the header', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  const header = page.locator('.site-header');
  const menu = header.getByRole('button', { name: 'Menu', exact: true });
  const nav = header.getByRole('navigation', { name: 'Main navigation' });
  const booking = header.getByRole('link', { name: 'Book a facility', exact: true });
  for (const width of [1920, 1440, 1280, 1024, 768, 390, 360, 320]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(booking).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `document at ${width}px`).toBe(width);
    if (width > 900) {
      await expect(menu).toBeHidden();
      const rows = await header.locator('.brand, .site-nav-item, .site-book, .theme-control select')
        .evaluateAll((controls) => new Set(controls.map((control) => {
          const { top, height } = control.getBoundingClientRect();
          return Math.round(top + height / 2);
        })).size);
      expect(rows, `desktop navigation at ${width}px`).toBe(1);
    } else await expect(nav).toBeHidden();
  }
  await menu.focus();
  await page.keyboard.press('Enter');
  const club = nav.getByRole('button', { name: 'Club', exact: true });
  await club.focus();
  await page.keyboard.press('Enter');
  await page.keyboard.press('Escape');
  await expect(club).toBeFocused();
  await expect(club).toHaveAttribute('aria-expanded', 'false');
  await page.keyboard.press('Escape');
  await expect(menu).toBeFocused();
  await expect(menu).toHaveAttribute('aria-expanded', 'false');

  await menu.click();
  await club.click();
  const track = nav.getByRole('link', { name: 'The Track', exact: true });
  await track.focus();
  await page.keyboard.press('Enter');
  const section = page.locator('#track');
  await expect(section).toBeFocused();
  await expect.poll(async () => (await section.boundingBox())!.y).toBeGreaterThan((await header.boundingBox())!.height);
  await expect(nav).toBeHidden();
});

test('equipment recovers from an unexpected successful response', async ({ page }) => {
  const catalogue = '**/api/v1/equipment/';
  await page.route(catalogue, (route) => route.fulfill({ json: { data: { records: [] } } }));
  await page.goto('/equipment');
  await expect(page.getByRole('heading', { name: 'Gear for your session' })).toBeVisible();
  await expect(page.getByRole('alert')).toHaveText('We received an unexpected equipment response. Please try again.');
  await page.unroute(catalogue);
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.locator('.equipment-card').first()).toBeVisible();
});
