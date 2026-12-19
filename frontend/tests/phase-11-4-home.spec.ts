import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('discovery opens from the sticky navigation and keeps carousel controls and sport details in sync', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/#home-sports');
  const section = page.locator('#home-sports');
  const select = section.getByLabel('Preview sport');
  await expect(select.locator('option')).toHaveCount(24);
  await expect(section.getByRole('group', { name: 'Discipline' }).getByRole('button')).toHaveCount(8);

  const carousel = section.getByLabel('Published sports carousel');
  await expect(carousel).toHaveAttribute('data-ready', '');
  const gap = await page.locator('.journey-route:not([inert])').evaluate(cards => {
    const heading = document.querySelector('#home-sports .landing-heading')!;
    return heading.getBoundingClientRect().top - cards.getBoundingClientRect().bottom;
  });
  expect(gap).toBeGreaterThanOrEqual(80);
  expect(gap).toBeLessThanOrEqual(100);
  await expect.poll(() => carousel.locator('[data-selected] .circular-carousel__tile').evaluateAll(tiles => {
    const bounds = tiles.map(tile => tile.getBoundingClientRect());
    return Math.max(...bounds.map(rect => rect.right)) - Math.min(...bounds.map(rect => rect.left));
  })).toBeGreaterThan(145);
  await carousel.focus();
  await expect(carousel).toBeFocused();
  expect(await carousel.evaluate(el => getComputedStyle(el).outlineStyle)).toBe('solid');
  await page.keyboard.press('ArrowRight');
  await expect(select).not.toHaveValue('cricket');
  await section.getByRole('button', { name: 'Previous sports' }).click();
  await expect(select).toHaveValue('cricket');
  await select.selectOption('judo');
  await expect(section.getByRole('heading', { name: 'Judo' })).toBeVisible();
  await expect(section.getByRole('link', { name: 'Explore Judo' })).toHaveAttribute('href', '/sports/judo');
  await section.getByRole('button', { name: /combat/i }).click();
  await expect(select.locator('option[value=judo]')).toBeAttached();
  await expect(select.locator('option[value=cricket]')).toHaveCount(0);
});

test('montage fetches only when visible, pauses while hidden, and responds to keyboard controls', async ({ page }) => {
  await page.goto('/');
  const video = page.locator('.manifesto-film video');
  await expect(video).not.toHaveAttribute('src');
  const film = page.locator('.manifesto-film');
  await film.scrollIntoViewIfNeeded();
  const pause = film.getByRole('button', { name: 'Pause montage' });
  await expect(video).toHaveAttribute('data-playing', 'true');
  await pause.focus();
  await page.keyboard.press('Space');
  await expect(video).toHaveJSProperty('paused', true);
  await expect(film.getByRole('button', { name: 'Play montage' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(video).toHaveAttribute('data-playing', 'true');

  await page.evaluate(() => {
    Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'hidden' });
    document.dispatchEvent(new Event('visibilitychange'));
  });
  await expect(video).toHaveJSProperty('paused', true);
  await page.evaluate(() => {
    Reflect.deleteProperty(document, 'visibilityState');
    document.dispatchEvent(new Event('visibilitychange'));
  });
  await expect(video).toHaveAttribute('data-playing', 'true');
  await page.locator('h1').scrollIntoViewIfNeeded();
  await expect(video).toHaveJSProperty('paused', true);
});

test('reduced motion keeps a stable mobile poster and playback errors restore it', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.route('**/media/landing/manifesto.webm', route => route.abort());
  await page.goto('/#home-tagline');
  const film = page.locator('.manifesto-film');
  await film.scrollIntoViewIfNeeded();
  const poster = film.locator('img');
  const video = film.locator('video');
  await expect.poll(() => poster.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(480);
  await expect(video).not.toHaveAttribute('src');
  const button = film.getByRole('button', { name: 'Play montage' });
  await button.click();
  await expect(video).toHaveAttribute('src', /\.webm$/);
  await expect(button).toBeVisible();
  await expect(video).toHaveCSS('opacity', '0');
  await button.click();
  await expect(video).toHaveAttribute('src', /\.mp4$/);
  await expect(video).toHaveAttribute('data-playing', 'true');
});

test('data saving keeps the manifesto on its poster until playback is requested', async ({ page }) => {
  await page.addInitScript(() => {
    const connection = Object.assign(new EventTarget(), { saveData: true, effectiveType: '4g' });
    Object.defineProperty(navigator, 'connection', { value: connection });
  });
  await page.goto('/#home-tagline');
  const film = page.locator('.manifesto-film');
  await film.scrollIntoViewIfNeeded();
  const video = film.locator('video');
  await expect(video).not.toHaveAttribute('src');
  await film.getByRole('button', { name: 'Play montage' }).click();
  await expect(video).toHaveAttribute('data-playing', 'true');
});

test('Judo uses the same disclosed training imagery in the preview, directory and profile', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await page.locator('#home-training').scrollIntoViewIfNeeded();
  const preview = page.getByRole('region', { name: 'Published coaches' });
  const next = preview.getByRole('button', { name: 'Next coach' });
  for (let steps = 0; steps < 7 && !await preview.getByText('Arjun Das').isVisible(); steps++) await next.click();
  await expect(preview.getByText('Arjun Das')).toBeVisible();
  await expect(preview.locator('img')).toHaveAttribute('src', '/media/sports-phase08/judo.webp');
  const profile = preview.getByRole('link', { name: 'View coach profile' });
  const path = await profile.getAttribute('href');
  await profile.click();
  const photo = page.locator('.coach-image');
  await expect(photo.locator('img')).toHaveAttribute('src', '/media/sports-phase08/judo.webp');
  await expect(photo.locator('figcaption')).toHaveText('Illustrative training imagery · Demo profile');
  await page.goto('/coaches');
  const card = page.locator('.coach-card[data-sport=judo]');
  await expect(card.getByRole('link', { name: 'View profile' })).toHaveAttribute('href', path!);
  await expect(card.locator('img')).toHaveAttribute('src', '/media/sports-phase08/judo.webp');
});

for (const colorScheme of ['dark', 'light'] as const) {
  test(`discovery and manifesto pass the ${colorScheme} accessibility scan`, async ({ page }) => {
    await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
    await page.goto('/#home-sports');
    await expect(page.locator('.sport-carousel-editorial')).toBeVisible();
    const report = await new AxeBuilder({ page }).include('#home-sports').include('#home-tagline')
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(report.violations).toEqual([]);
  });
}
