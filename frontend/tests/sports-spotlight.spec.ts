import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import type { CatalogueResponse } from '../src/catalogue/data';

const curated = ['Cricket', 'Football', 'Basketball', 'Badminton', 'Swimming', 'Tennis', 'Athletics', 'Boxing'];
test('all published sports drive DepthCarousel and catalogue filtering stays independent', async ({ page }) => {
  const catalogue = await page.request.get('/api/v1/sports/');
  const { sports } = await catalogue.json() as CatalogueResponse;
  const ordered = [...curated, ...sports.map(({ name }) => name).filter((name) => !curated.includes(name))];
  const last = ordered[ordered.length - 1];
  await page.goto('/sports');
  const region = page.getByRole('region', { name: 'Sports Spotlight' });
  const tabs = region.getByRole('tablist');
  const heading = region.getByRole('heading', { level: 3 });
  await expect(tabs.getByRole('tab')).toHaveText(ordered);
  await expect(heading).toHaveText('Cricket');
  await expect(region.getByRole('img', { name: /Mithali Raj/ })).toBeVisible();
  await expect(region.getByRole('link', { name: 'Explore sport' })).toHaveAttribute('href', '/sports/cricket');
  await expect(region.getByRole('link', { name: 'Explore facilities' })).toHaveAttribute('href', '/facilities?sport=cricket');
  await region.getByRole('button', { name: 'Previous featured sport' }).click();
  await expect(heading).toHaveText(last);
  await expect(region.locator('.spotlight-sweep')).toHaveCSS('animation-name', 'spotlight-sweep');
  await tabs.getByRole('tab', { name: last }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(tabs.getByRole('tab', { name: 'Cricket', selected: true })).toBeFocused();
  await page.keyboard.press('End');
  await expect(tabs.getByRole('tab', { name: last, selected: true })).toBeFocused();
  await page.keyboard.press('Home');
  await expect(heading).toHaveText('Cricket');
  const stage = region.locator('.depth-carousel');
  await stage.scrollIntoViewIfNeeded();
  const bounds = (await stage.boundingBox())!;
  const x = bounds.x + bounds.width * .55;
  const y = bounds.y + bounds.height * .5;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x - 173, y, { steps: 16 });
  await page.waitForTimeout(110);
  await page.mouse.up();
  await expect(heading).toHaveText('Football');
  await region.getByRole('button', { name: 'Next featured sport' }).click();
  await expect(heading).toHaveText('Basketball');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(region.locator('.spotlight-sweep')).toHaveCSS('animation-name', 'none');

  await page.getByRole('combobox', { name: 'Discipline' }).selectOption('Combat sports');
  await expect(page.getByRole('status')).toHaveText('5 sports');
  await expect(page.locator('.sport-card h3')).toHaveText(['Boxing', 'Karate', 'Taekwondo', 'Judo', 'Wrestling']);
  await page.getByRole('combobox', { name: 'Discipline' }).selectOption('Precision & indoor');
  await expect(page.getByRole('status')).toHaveText('2 sports');
  await expect(heading).toHaveText('Basketball');
  await page.goBack();
  await expect(page.getByRole('combobox', { name: 'Discipline' })).toHaveValue('Combat sports');
  await page.goForward();
  await expect(page.getByRole('combobox', { name: 'Discipline' })).toHaveValue('Precision & indoor');
  await page.getByRole('button', { name: 'Reset filters' }).click();
  await expect(page).toHaveURL(/\/sports$/);
  await page.getByRole('searchbox').fill('pickleball');
  await expect(page.locator('.sport-card h3')).toHaveText(['Pickleball']);
  await expect(tabs.getByRole('tab')).toHaveCount(24);
});

test('mobile Prism handles touch, three themes and all eight widths', async ({ page, context }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 390, height: 845 });
  await page.goto('/sports');
  const region = page.getByRole('region', { name: 'Sports Spotlight' });
  await expect(region.getByRole('tab', { name: 'Cricket', selected: true })).toBeVisible();
  const stage = region.locator('.spotlight-stage');
  await stage.scrollIntoViewIfNeeded();
  const bounds = (await stage.boundingBox())!;
  const x = Math.round(bounds.x + bounds.width * .6);
  const y = Math.round(bounds.y + bounds.height * .45);
  const device = await context.newCDPSession(page);
  await device.send('Emulation.setTouchEmulationEnabled', { enabled: true });
  await device.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
  await device.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: x - 95, y }] });
  await device.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await expect(region.getByRole('tab', { name: 'Football', selected: true })).toBeVisible();
  for (const theme of ['dark', 'light', 'system']) {
    await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
    for (const width of [320, 360, 390, 768, 1024, 1280, 1440, 1920]) {
      await page.setViewportSize({ width, height: 845 });
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    }
    if (theme !== 'system') {
      await page.setViewportSize({ width: 390, height: 845 });
      const scan = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
      expect(scan.violations.map(({ id, nodes }) => ({ id, nodes: nodes.map((node) => node.target) }))).toEqual([]);
    }
  }
});

test('all 24 API sports open with genuine details and only associated facilities offer booking links', async ({ page }) => {
  test.slow();
  const catalogue = await page.request.get('/api/v1/sports/');
  const { sports, categories } = await catalogue.json() as CatalogueResponse;
  expect(sports).toHaveLength(24);
  expect(new Set(sports.map(({ slug }) => slug)).size).toBe(24);
  expect(categories).toHaveLength(7);
  const sources = new Set<string>();
  for (const sport of sports) {
    const facilityResponse = await page.request.get('/api/v1/facilities/', { params: { sport: sport.slug } });
    const { facilities: listed } = await facilityResponse.json() as { facilities: unknown[] };
    await page.goto('/sports/' + sport.slug);
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(sport.name);
    await expect(page.locator('#sport-overview + p')).toHaveText(sport.description);
    await expect(page.getByRole('region', { name: 'What to bring' }).getByRole('listitem')).toHaveText(sport.equipment);
    const image = page.locator('.sport-detail-image img');
    await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.naturalWidth)).toBeGreaterThan(0);
    const source = await image.getAttribute('src');
    expect(source).toMatch(/\.webp$/);
    sources.add(source!);
    const facilities = page.getByRole('region', { name: sport.name + ' facilities' });
    if (!listed.length) {
      await expect(facilities).toContainText('No bookable facilities are currently listed');
      await expect(facilities.locator('a[href*="/book"]')).toHaveCount(0);
    } else {
      await expect(facilities.getByRole('link', { name: 'Find ' + sport.name.toLowerCase() + ' facilities' })).toBeVisible();
      await expect(facilities.locator('a[href$="/book"]').first()).toBeVisible();
    }
  }
  expect(sources.size).toBe(24);
});
