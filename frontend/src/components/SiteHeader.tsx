import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { useIdentity } from '../identity/Session';
import { Brand } from './Brand';
import { Icon } from './Icon';
import { ThemeControl } from './ThemeControl';
import './site-header.css';

const groups = [
  { id: 'train', label: 'Train', links: [
    { to: '/coaches', label: 'Coaches' },
    { to: '/programmes', label: 'Programmes' },
  ] },
  { id: 'club', label: 'Club', links: [
    { to: '/clubs', label: 'Discover clubs' },
    { to: '/for-clubs', label: 'For clubs' },
    { to: '/memberships', label: 'Memberships' },
    { to: '/equipment', label: 'Equipment' },
    { to: '/events', label: 'Events' },
    { to: '/#track', label: 'The Track' },
  ] },
] as const;

export function SiteHeader() {
  const { pathname, search, hash } = useLocation();
  const { session, signOut } = useIdentity();
  const [menuOpen, setMenuOpen] = useState(false);
  const [openGroup, setOpenGroup] = useState<string>();
  const [sessionNotice, setSessionNotice] = useState('');
  const header = useRef<HTMLElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const isTrack = pathname === '/' && hash === '#track';
  const isFacilities = /^\/(facilities|venues)(\/|$)/i.test(pathname);
  const next = pathname + search + (['#track', '#availability'].includes(hash) ? hash : '');

  function closeMenus() {
    setMenuOpen(false);
    setOpenGroup(undefined);
  }

  useEffect(() => {
    closeMenus();
  }, [pathname, hash]);

  useEffect(() => {
    if (!menuOpen && !openGroup) return;
    function dismiss(event: PointerEvent) {
      if (!header.current?.contains(event.target as Node)) closeMenus();
    }
    document.addEventListener('pointerdown', dismiss);
    return () => document.removeEventListener('pointerdown', dismiss);
  }, [menuOpen, openGroup]);

  return (
    <header ref={header} className="site-header" data-home={pathname === '/' || undefined} onBlur={(event) => {
      if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) closeMenus();
    }} onKeyDown={(event) => {
      if (event.key !== 'Escape') return;
      if (openGroup) {
        event.preventDefault();
        document.getElementById(`site-group-${openGroup}`)?.focus();
        setOpenGroup(undefined);
      } else if (menuOpen) {
        event.preventDefault();
        menuButton.current?.focus();
        closeMenus();
      }
    }}>
      <div className="site-nav wrap">
        <Brand variant="navigation" homeLink />
        <button className="site-menu-toggle" type="button" ref={menuButton} aria-expanded={menuOpen}
          aria-controls="site-menu" aria-label="Menu" onClick={() => {
            if (menuOpen) closeMenus();
            else setMenuOpen(true);
          }}>
          <span className="site-menu-icon" aria-hidden="true"><span /><span /></span>
        </button>
        <div id="site-menu" className="site-menu" data-open={menuOpen}>
          <nav aria-label="Main navigation" className="site-destinations">
            <Link to="/" className="site-nav-item" aria-current={pathname === '/' && !isTrack ? 'page' : undefined} onClick={closeMenus}>Home</Link>
            <NavLink to="/sports" className="site-nav-item" onClick={closeMenus}>Sports</NavLink>
            {groups.map(({ id, label, links }) => {
              const expanded = openGroup === id;
              const current = links.some(({ to }) => to === '/#track' ? isTrack : pathname === to || pathname.startsWith(to + '/'));
              return <div className="site-group" key={id}>
                <button className="site-nav-item site-group-toggle" type="button" id={`site-group-${id}`} aria-expanded={expanded}
                  aria-controls={`site-links-${id}`} data-current={current}
                  onClick={() => setOpenGroup(expanded ? undefined : id)}>
                  {label}<Icon name="chevron" size={14} />
                </button>
                <div className="site-subnav" id={`site-links-${id}`} data-open={expanded}>
                  {links.map(({ to, label: linkLabel }) => to === '/#track'
                    ? <Link key={to} to={to} onClick={closeMenus} aria-current={isTrack ? 'location' : undefined}>{linkLabel}</Link>
                    : <NavLink key={to} to={to} onClick={closeMenus}>{linkLabel}</NavLink>)}
                </div>
              </div>;
            })}
          </nav>
          <div className="site-identity" role="group" aria-label="Account actions">
            {session?.user ? <>
              <Link className="site-nav-item identity-primary" to={session.user.emailVerified ? '/account' : '/verify-email'} onClick={closeMenus}>
                {session.user.emailVerified ? 'Account' : 'Verify email'}
              </Link>
              <button className="site-nav-item" type="button" onClick={() => {
                setSessionNotice('');
                void signOut().catch(() => setSessionNotice('Sign-out is temporarily unavailable. Try again.'));
              }}>Sign out</button>
            </> : <>
              <Link className="site-nav-item" to={'/login?next=' + encodeURIComponent(next)} onClick={closeMenus}>Sign in</Link>
              <Link className="site-nav-item identity-primary" to="/register" onClick={closeMenus}>Sign up</Link>
            </>}
          </div>
        </div>
        <div className="site-actions">
          <Link className="button site-book" to="/facilities" aria-label="Book a facility" aria-current={isFacilities ? 'page' : undefined} onClick={closeMenus}>
            <span>Book<span className="site-book-full"> a facility</span></span><Icon name="diagonal" size={16} />
          </Link>
          <ThemeControl />
        </div>
      </div>
      <div className="site-scroll-progress" aria-hidden="true" />
      {sessionNotice && <p role="alert" className="site-notice">{sessionNotice}</p>}
    </header>
  );
}
