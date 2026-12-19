import { lazy, Suspense, useEffect, useRef } from 'react';
import { Link, Outlet, Route, Routes, useLocation, useMatch, useNavigationType } from 'react-router-dom';
import { Brand } from './components/Brand';
import { SiteHeader } from './components/SiteHeader';
import { Icon } from './components/Icon';
import { Home } from './pages/Home';
import { SessionProvider } from './identity/Session';
import './styles/experience.css';
import './styles/interior.css';

const Catalogue = lazy(() => import('./pages/Catalogue'));
const SportDetail = lazy(() => import('./pages/SportDetail'));
const Lab = import.meta.env.DEV ? lazy(() => import('./pages/Lab')) : null;
const BrandSpecimen = import.meta.env.DEV ? lazy(() => import('./pages/BrandSpecimen')) : null;
const GoogleSignInLab = import.meta.env.DEV ? lazy(() => import('./pages/GoogleSignInLab')) : null;
const AuthExperience = lazy(() => import('./pages/AuthExperience'));
const Account = lazy(() => import('./pages/Account'));
const FacilityDiscovery = lazy(() => import('./pages/FacilityDiscovery'));
const Booking = lazy(() => import('./pages/Booking'));
const ReservationDetail = lazy(() => import('./pages/ReservationDetail'));
const Memberships = lazy(() => import('./pages/Memberships'));
const Commerce = lazy(() => import('./commerce/routes'));
const Coaches = lazy(() => import('./coaching/Public').then((module) => ({ default: module.Coaches })));
const CoachProfile = lazy(() => import('./coaching/Public').then((module) => ({ default: module.CoachProfile })));
const Programmes = lazy(() => import('./coaching/Public').then((module) => ({ default: module.Programmes })));
const ProgrammeDetail = lazy(() => import('./coaching/Public').then((module) => ({ default: module.ProgrammeDetail })));
const CoachingWorkspace = lazy(() => import('./coaching/Workspace'));
const Training = lazy(() => import('./coaching/Training'));
const Attendance = lazy(() => import('./coaching/Attendance'));
const Progress = lazy(() => import('./progress/Progress'));
const Equipment = lazy(() => import('./equipment/Equipment'));
const Events = lazy(() => import('./events/Events'));
const Analytics = lazy(() => import('./reporting/Analytics'));
const Clubs = lazy(() => import('./clubs/PublicClubs').then(module => ({ default: module.ClubDirectory })));
const ClubProfile = lazy(() => import('./clubs/PublicClubs').then(module => ({ default: module.ClubPublicProfile })));
const ForClubs = lazy(() => import('./clubs/PublicClubs').then(module => ({ default: module.ForClubs })));
const ClubOwner = lazy(() => import('./clubs/ClubManagement').then(module => ({ default: module.ClubOwner })));
const ClubApplication = lazy(() => import('./clubs/ClubManagement').then(module => ({ default: module.ClubApplicationPage })));
const ClubWorkspace = lazy(() => import('./clubs/ClubManagement').then(module => ({ default: module.ClubWorkspace })));
const ClubReview = lazy(() => import('./clubs/ClubManagement').then(module => ({ default: module.ClubReview })));

function Layout() {
  const { pathname, hash } = useLocation();
  const navigation = useNavigationType();
  const lastPath = useRef(pathname);
  const isHome = pathname === '/';
  const isSportDetail = useMatch('/sports/:slug') !== null;
  const isCatalogue = useMatch('/sports') !== null;
  const isFacilityPage = /^\/(facilities|venues)(\/|$)/i.test(pathname);
  const isMembershipPage = /^\/memberships(?:\/|$)/i.test(pathname);
  const publicMotion = /^\/(?:sports|memberships|coaches|programmes|events|equipment)(?:\/[^/]+)?$|^\/facilities$|^\/venues(?:\/[^/]+(?:\/facilities\/[^/]+)?)?$/.test(pathname);

  useEffect(() => {
    const samePage = lastPath.current === pathname;
    lastPath.current = pathname;
    if (hash) {
      const smooth = samePage && navigation !== 'POP' && matchMedia('(prefers-reduced-motion: no-preference)').matches;
      const findTarget = () => {
        const target = document.getElementById(hash.slice(1));
        if (!target) return false;
        target.scrollIntoView({ behavior: smooth ? 'smooth' : 'instant' });
        target.focus({ preventScroll: true });
        return true;
      };
      if (!findTarget()) {
        const main = document.getElementById('main');
        if (!main) return;
        const observer = new MutationObserver(() => { if (findTarget()) observer.disconnect(); });
        observer.observe(main, { childList: true, subtree: true });
        return () => observer.disconnect();
      }
    } else if (navigation !== 'POP') {
      window.scrollTo({ top: 0, left: 0, behavior: 'instant' });
      document.getElementById('main')?.focus({ preventScroll: true });
    }
    // Search-only changes keep their current scroll and focus.
  }, [pathname, hash]);

  return (
    <>
      <a className="skip-link" href="#main">Skip to content</a>
      <SiteHeader />
      <main id="main" data-public-motion={publicMotion || undefined}
        className={isHome ? undefined : 'interior-route' + (isSportDetail || isCatalogue || isFacilityPage || isMembershipPage ? ' sport-detail-main' : '')}
        tabIndex={-1}>
        <Suspense fallback={<p className="wrap route-loading" role="status">Loading page…</p>}><Outlet /></Suspense>
      </main>
      <footer className={isHome ? 'site-footer site-footer--arena' : 'site-footer'}>
        <div className="wrap footer-inner">
          <div><Brand variant="footer" homeLink /><p>The Athlete’s Operating System</p></div>
          {isHome ? (
            <nav className="arena-footer-nav" aria-label="Footer navigation">
              <div><h2>Play</h2>
                <Link to="/sports">Sports</Link>
                <Link to="/facilities">Facilities</Link>
                <Link to="/clubs">Discover clubs</Link>
                <Link to="/events">Events</Link>
              </div>
              <div><h2>Train</h2>
                <Link to="/coaches">Coaches</Link>
                <Link to="/programmes">Programmes</Link>
                <Link to="/equipment">Equipment</Link>
                <Link to="/#track">The Track</Link>
              </div>
              <div><h2>Club</h2>
                <Link to="/memberships">Memberships</Link>
                <Link to="/for-clubs">For clubs</Link>
                <Link to="/#home-business">Venue operations</Link>
                <Link to="/account">Account</Link>
              </div>
            </nav>
          ) : <Link to="/sports">Sports catalogue <Icon name="diagonal" /></Link>}
        </div>
      </footer>
    </>
  );
}

export function MissingPage({ title = 'Page not found' }: { title?: string }) {
  return <section className="wrap empty-page"><h1>{title}</h1><Link className="button" to="/sports">Browse sports <Icon name="arrow" /></Link></section>;
}

export function App() {
  return (
    <SessionProvider>
      <Routes>
        {['login', 'register', 'verify-email', 'forgot-password', 'reset-password'].map((path) => (
          <Route key={path} path={path} element={
            <Suspense fallback={<main className="wrap route-loading"><p role="status">Loading account services…</p></main>}>
              <AuthExperience />
            </Suspense>
          } />
        ))}
        <Route path="account" element={
          <Suspense fallback={<main className="wrap route-loading"><p role="status">Loading account services…</p></main>}>
            <Account />
          </Suspense>
        } />
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="sports" element={<Catalogue />} />
          <Route path="sports/:slug" element={<SportDetail />} />
          <Route path="clubs" element={<Clubs />} />
          <Route path="clubs/:slug" element={<ClubProfile />} />
          <Route path="for-clubs" element={<ForClubs />} />
          <Route path="club-owner" element={<ClubOwner />} />
          <Route path="club-owner/applications/:reference" element={<ClubApplication />} />
          <Route path="club-owner/:slug" element={<ClubWorkspace />} />
          <Route path="club-review" element={<ClubReview />} />
          <Route path="club-review/:reference" element={<ClubReview />} />
          <Route path="facilities" element={<FacilityDiscovery />} />
          <Route path="memberships" element={<Memberships />} />
          <Route path="memberships/:slug" element={<Memberships />} />
          <Route path="coaches" element={<Coaches />} />
          <Route path="coaches/:reference" element={<CoachProfile />} />
          <Route path="account/progress" element={<Progress />} />
          <Route path="account/achievements" element={<Progress />} />
          <Route path="staff/analytics" element={<Analytics />} />
          <Route path="programmes" element={<Programmes />} />
          <Route path="programmes/:reference" element={<ProgrammeDetail />} />
          {['equipment', 'equipment/:reference', 'account/equipment', 'staff/equipment'].map((path) =>
            <Route key={path} path={path} element={<Equipment />} />)}
          {['events', 'events/:reference', 'account/events', 'staff/events'].map((path) =>
            <Route key={path} path={path} element={<Events />} />)}
          {['training/sessions/:reference', 'account/training', 'account/training/:reference',
            'staff/coaching/enrolments/:reference', 'account/coaching/rosters/:reference']
            .map((path) => <Route key={path} path={path} element={<Training />} />)}
          {['staff/coaching/check-in', 'staff/coaching/check-in/:reference', 'staff/coaching/attendance',
            'staff/coaching/attendance/:reference', 'account/coaching/attendance', 'account/coaching/attendance/:reference',
            'account/training/attendance'].map((path) => <Route key={path} path={path} element={<Attendance />} />)}
          {['staff/coaching', 'staff/coaching/coaches', 'staff/coaching/coaches/:reference',
            'staff/coaching/programmes', 'staff/coaching/programmes/:reference', 'staff/coaching/schedule', 'account/coaching']
            .map((path) => <Route key={path} path={path} element={<CoachingWorkspace />} />)}
          {['memberships/:slug/checkout', 'account/orders', 'account/orders/:reference', 'account/orders/:reference/documents', 'account/orders/:reference/adjustments/:adjustment',
            'commerce', 'commerce/leads/:reference', 'commerce/payments/:reference', 'commerce/orders/:reference',
            'commerce/orders/:reference/documents', 'commerce/orders/:reference/adjustments/:adjustment',
            'commerce/refunds/:reference', 'commerce/reconciliations/:reference'].map((path) => <Route key={path} path={path} element={<Commerce />} />)}
          <Route path="venues" element={<FacilityDiscovery />} />
          <Route path="venues/:venueSlug" element={<FacilityDiscovery />} />
          <Route path="venues/:venueSlug/facilities/:facilitySlug" element={<FacilityDiscovery />} />
          <Route path="venues/:venueSlug/facilities/:facilitySlug/book" element={<Booking />} />
          <Route path="account/reservations/:reference" element={<ReservationDetail />} />
          {Lab && <Route path="lab" element={<Lab />} />}
          {BrandSpecimen && <Route path="lab/brand" element={<BrandSpecimen />} />}
          {GoogleSignInLab && <Route path="lab/google" element={<GoogleSignInLab />} />}
          <Route path="*" element={<MissingPage />} />
        </Route>
      </Routes>
    </SessionProvider>
  );
}
