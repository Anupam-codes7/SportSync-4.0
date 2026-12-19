import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Icon, type IconName } from '../../components/Icon';

export function useNearSection() {
  const ref = useRef<HTMLElement>(null);
  const [near, setNear] = useState(false);
  useEffect(() => {
    if (!ref.current || !('IntersectionObserver' in window)) { setNear(true); return; }
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) { setNear(true); observer.disconnect(); }
    }, { rootMargin: '350px' });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, near] as const;
}

export function LandingHeading({ id, label, title, lines, children, action }: {
  id: string; label: string; title: string; lines?: readonly string[]; children?: ReactNode; action?: ReactNode;
}) {
  return <header className="landing-heading">
    <div><p className="eyebrow">{label}</p><h2 id={id} aria-label={lines ? title : undefined}>
      {lines ? lines.map((line) => <span className="cinematic-line" key={line}>{line}{' '}</span>) : title}
    </h2>{children && <p className="landing-intro">{children}</p>}</div>
    {action}
  </header>;
}

export function LandingLink({ to, children, primary = false }: { to: string; children: ReactNode; primary?: boolean }) {
  return <Link to={to} className={primary ? 'button' : 'text-link'} data-interactive="cta" data-cursor="cta">
    <span>{children}</span><Icon name="diagonal" size={17} />
  </Link>;
}

export function LandingChoices<T extends string>({ label, options, value, onSelect, variant = 'pill' }: {
  label: string; options: readonly (readonly [T, string, IconName?])[]; value: T; onSelect: (value: T) => void;
  variant?: 'pill' | 'card' | 'step';
}) {
  const current = options.findIndex(([key]) => key === value);
  return <div className="landing-choices" data-variant={variant} role="group" aria-label={label}
    style={variant === 'step' ? { '--step-progress': (current + 1) / options.length } as CSSProperties : undefined}>
    {options.map(([key, name, icon], index) => <button type="button" key={key} aria-pressed={value === key}
      aria-current={variant === 'step' && value === key ? 'step' : undefined} onClick={() => onSelect(key)}
      data-reached={variant === 'step' && index < current || undefined}>
      {variant === 'step' && <span className="choice-step" aria-hidden="true">0{index + 1}</span>}
      {icon && <Icon name={icon} size={21} />}<span>{name}</span>
    </button>)}
  </div>;
}

export function LandingError({ message, retry }: { message: string; retry: () => void }) {
  return <div className="landing-error"><p role="alert">{message}</p><button className="button button--ghost" type="button" onClick={retry}>Try again</button></div>;
}
