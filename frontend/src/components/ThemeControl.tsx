import { useEffect, useState } from 'react';
import { Icon } from './Icon';

const themes = ['system', 'dark', 'light'] as const;
type Theme = typeof themes[number];
const storageKey = 'sportsync-theme';

export function ThemeControl() {
  const [theme, setTheme] = useState<Theme | null>(null);

  useEffect(() => {
    const preference = document.documentElement.dataset.themePreference;
    setTheme(preference === 'light' || preference === 'system' ? preference : 'dark');
  }, []);

  useEffect(() => {
    if (!theme) return;
    const media = matchMedia('(prefers-color-scheme: dark)');
    const update = () => {
      const resolved = theme === 'system' ? (media.matches ? 'dark' : 'light') : theme;
      const root = document.documentElement;
      root.dataset.themePreference = theme;
      root.dataset.theme = resolved;
      root.style.removeProperty('background-color');
      const background = getComputedStyle(root).getPropertyValue('--background').trim();
      document.querySelector('meta[name="theme-color"]')?.setAttribute('content', background);
    };
    update();
    if (theme === 'system') {
      media.addEventListener('change', update);
      return () => media.removeEventListener('change', update);
    }
  }, [theme]);

  return (
    <label className="theme-control" title="Colour theme">
      <Icon name={theme === 'system' ? 'system' : theme === 'light' ? 'appearance' : 'moon'} />
      <span className="sr-only">Colour theme</span>
      <select id={storageKey} value={theme ?? 'dark'} onChange={(event) => {
        const value = event.target.value as Theme;
        setTheme(value);
        try { localStorage.setItem(storageKey, value); } catch { /* Appearance remains available for this visit. */ }
      }}>
        {themes.map((option) => <option key={option} value={option}>{option[0].toUpperCase() + option.slice(1)}</option>)}
      </select>
      <span className="theme-control-chevron"><Icon name="chevron" size={12} /></span>
    </label>
  );
}
