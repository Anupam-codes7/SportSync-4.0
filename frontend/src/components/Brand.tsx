import { Link } from 'react-router-dom';
import { symbolBox, symbolPaths, wordmarkBox, wordmarkPaths, wordmarkTransform } from './brandGeometry';
import './brand.css';

type BrandProps = {
  variant?: 'primary' | 'navigation' | 'footer' | 'compact' | 'wordmark' | 'stacked';
  tone?: 'theme' | 'light' | 'dark' | 'monochrome';
  homeLink?: boolean;
  reveal?: boolean;
  size?: number;
  label?: string;
  tagline?: boolean;
};

export function Brand({ variant = 'primary', tone = 'theme', homeLink = false, reveal = false,
  size, label = 'SportSync', tagline = variant === 'stacked' }: BrandProps) {
  const className = 'brand brand--' + variant + ' brand--' + tone + (reveal ? ' brand--reveal' : '');
  const artwork = (
    <span className="brand-artwork" aria-hidden="true">
      <span className="brand-lockup">
        {variant !== 'wordmark' && <svg className="brand-mark" viewBox={symbolBox} width={749} height={524} focusable="false">
          {symbolPaths.map(([part, d], index) => <path key={index} data-part={part} d={d} />)}
        </svg>}
        {variant !== 'compact' && <svg className="brand-wordmark" viewBox={wordmarkBox} width={280} height={34} focusable="false">
          <g transform={wordmarkTransform}>
            {wordmarkPaths.map(([part, d, offset], index) =>
              <path key={index} data-part={part} d={d} transform={offset ? `translate(${offset} 0)` : undefined} />)}
          </g>
        </svg>}
      </span>
      {tagline && variant !== 'compact' && <span className="brand-tagline">Your Sporting Hub</span>}
    </span>
  );
  const style = size ? { fontSize: size } : undefined;

  if (homeLink) return <Link to="/" className={className} style={style} aria-label={`${label} home`}>{artwork}</Link>;
  return <span className={className} style={style} role="img" aria-label={tagline && variant !== 'compact' ? `${label} — Your Sporting Hub` : label}>{artwork}</span>;
}
