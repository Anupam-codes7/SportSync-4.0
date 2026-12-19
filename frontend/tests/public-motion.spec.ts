import { expect, test } from '@playwright/test';

test('catalogue edge light follows the mouse and respects reduced motion', async ({ page }) => {
  await page.goto('/sports');
  const link = page.locator('.sport-card a').first();
  await link.hover({ position: { x: 30, y: 45 } });
  const first = await link.evaluate((node) => node.style.getPropertyValue('--edge-x'));
  expect(parseFloat(first)).toBeGreaterThan(20);
  await expect(link.locator('.sport-card-edge')).toHaveCSS('opacity', '1');
  await link.hover({ position: { x: 90, y: 45 } });
  expect(await link.evaluate((node) => parseFloat(node.style.getPropertyValue('--edge-x')))).toBeGreaterThan(parseFloat(first));
  await page.getByRole('searchbox').hover();
  await expect(link).not.toHaveAttribute('data-edge-light', '');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await link.hover();
  await expect(link.locator('.sport-card-edge')).toHaveCSS('display', 'none');
});

test('journey milestones follow scroll and revert to static accents with reduced motion', async ({ page }) => {
  await page.goto('/');
  const story = page.locator('#track');
  const step = story.locator('li').last();
  const progress = () => step.evaluate((node) => {
    const transform = getComputedStyle(node, '::after').transform;
    return transform === 'none' ? 1 : new DOMMatrixReadOnly(transform).a;
  });
  await expect.poll(async () => {
    await story.evaluate((node) => scrollTo({
      top: node.getBoundingClientRect().top + scrollY - innerHeight * .88,
      behavior: 'instant',
    }));
    return progress();
  }).toBe(0);
  await story.evaluate((node) => node.scrollIntoView({ block: 'center', behavior: 'instant' }));
  await expect.poll(progress).toBeGreaterThan(.5);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect.poll(progress).toBe(1);
  await expect(step.getByRole('heading')).toBeVisible();
});

test('native scroll progress reverses and public history restores a landing position', async ({ page }) => {
  await page.goto('/');
  const meter = page.locator('.site-scroll-progress');
  const progress = () => meter.evaluate((node) => {
    const transform = getComputedStyle(node).transform;
    return transform === 'none' ? -1 : new DOMMatrixReadOnly(transform).a;
  });
  await expect.poll(progress).toBe(0);
  const sports = page.locator('#home-sports');
  const browse = sports.getByRole('link', { name: 'Explore all sports' });
  await browse.scrollIntoViewIfNeeded();
  await expect.poll(progress).toBeGreaterThan(.025);
  const position = await page.evaluate(() => window.scrollY);
  await browse.click();
  await expect(page).toHaveURL(/\/sports$/);
  await page.goBack();
  await expect(page).toHaveURL(/\/$/);
  await expect.poll(async () => Math.abs(await page.evaluate(() => window.scrollY) - position)).toBeLessThan(80);
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
  await expect.poll(progress).toBe(0);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(meter).toBeHidden();
  await expect(page.getByRole('link', { name: 'Explore SportSync' })).toBeVisible();
});

test('changing intentions updates the destinations immediately and retires the previous cards', async ({ page }) => {
  await page.goto('/#home-ecosystem');
  const section = page.locator('#home-ecosystem');
  const steps = section.getByRole('list', { name: 'Your suggested steps' });
  await expect(steps.getByRole('heading', { name: 'Pick a sport' })).toBeVisible();
  await section.getByRole('button', { name: 'Learn', exact: true }).press('Enter');
  await expect(steps.getByRole('link', { name: 'Meet the coaches' })).toHaveAttribute('href', '/coaches');
  await expect(section.getByRole('link', { name: 'Find a facility' })).toHaveCount(0);
  await expect(section.locator('.journey-route--departing')).toHaveCount(0);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await section.getByRole('button', { name: 'Join a club' }).click();
  await expect(steps.getByRole('link', { name: 'Open Athlete Pass' })).toHaveAttribute('href', '/account?section=memberships');
  await expect(section.locator('.journey-route--departing')).toHaveCount(0);
});
