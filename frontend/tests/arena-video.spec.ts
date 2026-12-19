import { expect, test } from '@playwright/test';

for (const width of [1440, 390]) {
  test('the hero loads only the appropriate athletics artwork at ' + width + 'px', async ({ page }) => {
    const media = new Set<string>();
    page.on('request', (request) => {
      const pathname = new URL(request.url()).pathname;
      if (/athletics-foreground.*webp|\.(webm|mp4)$/.test(pathname)) media.add(pathname);
    });
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('/');
    const athlete = page.getByRole('img', { name: 'An Indian woman and man sprinting' });
    await expect.poll(() => athlete.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);
    const expected = width === 390 ? 'athletics-foreground-mobile.webp' : 'athletics-foreground.webp';
    expect([...media]).toEqual(['/media/velocity/' + expected]);
    await expect(page.locator('.hero video')).toHaveCount(0);
  });
}
