import { expect, test } from '@playwright/test';

const WIDTHS = [1440, 390, 320] as const;

test('sport card keyboard focus: closest(.sport-card), Enter navigation, focus-visible, both themes', async ({ page }) => {
  for (const width of WIDTHS) {
    for (const theme of ['dark', 'light'] as const) {
      await page.setViewportSize({ width, height: width < 768 ? 844 : 900 });
      await page.goto('/sports');
      await page.getByRole('combobox', { name: 'Colour theme' }).selectOption(theme);
      await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
      await expect(page.getByRole('status')).toHaveText('24 sports');

      let reachedCard = false;
      for (let i = 0; i < 30; i++) {
        await page.keyboard.press('Tab');
        const info = await page.evaluate(() => {
          const el = document.activeElement as HTMLElement | null;
          if (!el) return null;
          return {
            tag: el.tagName,
            href: el.getAttribute('href'),
            closestCard: el.closest('.sport-card') ? 'yes' : 'no',
            focusVisible: el.matches(':focus-visible'),
          };
        });
        if (info?.closestCard === 'yes' && info?.href?.includes('/sports/')) {
          reachedCard = true;
          expect(info.tag).toBe('A');
          expect(info.focusVisible).toBe(true);
          break;
        }
      }
      expect(reachedCard).toBe(true);

      await page.keyboard.press('Enter');
      await expect(page).toHaveURL(/\/sports\/[a-z-]+$/);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    }
  }
});
