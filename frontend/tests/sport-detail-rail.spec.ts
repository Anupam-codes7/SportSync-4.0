import { expect, test } from '@playwright/test';

test('sport details lead to equipment and training with the sport filter already applied', async ({ page }) => {
  await page.goto('/sports/badminton');
  const next = page.getByRole('region', { name: 'More ways to play Badminton' });
  await expect(next.getByRole('link', { name: 'Find upcoming events' })).toHaveAttribute('href', '/events?sport=badminton');
  await expect(next.getByRole('link', { name: 'Find coaches' })).toHaveAttribute('href', '/coaches?sport=badminton');
  await next.getByRole('link', { name: 'Browse equipment' }).click();
  await expect(page.getByRole('combobox', { name: 'Sport' })).toHaveValue('badminton');
  await expect(page.getByRole('combobox', { name: 'Sport' }).locator('option:checked')).toHaveText('Badminton');
  await page.goBack();
  await next.getByRole('link', { name: 'Explore training programmes' }).click();
  await expect(page.getByRole('combobox', { name: 'Sport' })).toHaveValue('badminton');
  await expect(page.getByRole('link', { name: 'Find a coach' })).toHaveAttribute('href', '/coaches?sport=badminton');
});
import type { CatalogueResponse, Sport } from '../src/catalogue/data';

test('detail renders published facts, visible illustrations and links to other published sports', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const [detail, catalogue] = await Promise.all([
    page.request.get('/api/v1/sports/badminton/'),
    page.request.get('/api/v1/sports/'),
  ]);
  expect(detail.ok()).toBe(true);
  expect(catalogue.ok()).toBe(true);
  const sport = await detail.json() as Sport;
  const { sports } = await catalogue.json() as CatalogueResponse;
  const anotherSport = sports.find((item) => item.slug !== sport.slug && item.category === sport.category)!;

  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/sports/badminton');
    const image = page.getByRole('img', { name: sport.imageAlt });
    await expect(image).toBeVisible();
    await expect(image).toHaveCSS('transform', 'none');
    expect(await image.evaluate(async (element: HTMLImageElement) => {
      await element.decode();
      return element.getBoundingClientRect().height;
    })).toBeGreaterThan(150);
    await expect(page.getByText('Illustrative image', { exact: true })).toHaveCount(0);

    const rail = page.getByRole('region', { name: 'Sport information' });
    await expect(rail.locator('dd')).toHaveText([sport.category, sport.setting, sport.format]);
    await expect(page.getByRole('region', { name: 'About badminton' })).toContainText(sport.description);
    await expect(page.getByRole('region', { name: 'What to bring' }).getByRole('listitem')).toHaveText(sport.equipment);

    const related = page.getByRole('navigation', { name: 'Explore more sports' });
    const link = related.getByRole('link', { name: anotherSport.name + ' ' + anotherSport.category, exact: true });
    await expect(link).toHaveAttribute('href', '/sports/' + anotherSport.slug);
    await expect(related.locator('a[href="/sports/badminton"]')).toHaveCount(0);
    await link.click();
    await expect(page.getByRole('heading', { name: anotherSport.name, exact: true, level: 1 })).toBeVisible();
  }
});
