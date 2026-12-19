import { lazy, Suspense, useState } from 'react';
import { Link } from 'react-router-dom';
import { Brand } from '../../components/Brand';
import { Icon } from '../../components/Icon';
import { useRequest } from '../../catalogue/useRequest';
import { clubRequest, type Club } from '../../clubs/api';
import { LandingChoices, LandingHeading, LandingLink, useNearSection } from './LandingParts';
import { TrainingCarousel } from './TrainingCarousel';
import { SportGeometry } from './SportGeometry';

const MembershipPreview = lazy(() => import('../../memberships/MembershipPreview'));
const loadClubPreview = (key: string, signal: AbortSignal) => key
  ? clubRequest<{ clubs: Club[] }>('clubs/?limit=1', { signal })
  : Promise.resolve(null);
const trainingSteps = [
  { title: 'Find a coach', description: 'Browse published coaching profiles by sport.', to: '/coaches' },
  { title: 'Join a programme', description: 'Explore structured training and check session enrolment.', to: '/programmes' },
  { title: 'Follow your progress', description: 'Finalized attendance and participation support the private athlete record.', to: '/account/progress' },
];

export function TrainingStory() {
  const [ref, near] = useNearSection();
  const preview = <figure className="landing-image coaching-image" data-parallax>
    <img src="/media/landing/coaching-community.webp" srcSet="/media/landing/coaching-community-small.webp 640w, /media/landing/coaching-community.webp 1440w"
      sizes="(max-width: 760px) 94vw, 50vw" width="1440" height="960" loading="lazy" decoding="async"
      alt="An Indian coach demonstrates a badminton grip to adult players" />
    <figcaption>Generated training illustration</figcaption>
  </figure>;

  return <section ref={ref} className="landing-band" id="home-training" tabIndex={-1} aria-labelledby="home-training-heading">
    <div className="wrap training-story">
      {near ? <TrainingCarousel fallback={preview} /> : preview}
      <div>
        <LandingHeading id="home-training-heading" label="Coaching & training" title="Train beyond limits.">
          Get guidance, make time for practice and see the participation you have put in.
        </LandingHeading>
        <ol className="training-steps">
          {trainingSteps.map(({ title, description, to }) => <li key={title}>
            <LandingLink to={to}>{title}</LandingLink><p>{description}</p>
          </li>)}
        </ol>
      </div>
    </div>
  </section>;
}

export function MembershipStory() {
  const [ref, near] = useNearSection();
  const [benefitsOpen, setBenefitsOpen] = useState(false);
  return <section className="landing-band landing-band--surface" id="home-memberships" tabIndex={-1} aria-labelledby="home-membership-title" ref={ref}>
    <div className="wrap membership-home">
      <div className="membership-story">
        <div>
          <LandingHeading id="home-membership-title" label="Membership & Athlete Pass" title="Your access. Your game." lines={['Your access.', 'Your game.']}>
            Compare published plans, check your membership validity and open your Athlete Pass for venue staff to verify.
          </LandingHeading>
          <div className="landing-actions">
            <LandingLink to="/memberships" primary>Compare memberships</LandingLink>
            <LandingLink to="/account?section=memberships">Open Athlete Pass</LandingLink>
          </div>
            <div className="benefit-reveal">
              <button className="button button--ghost" type="button" aria-expanded={benefitsOpen} aria-controls="membership-benefits"
                onClick={() => setBenefitsOpen(!benefitsOpen)}>
                <Icon name="medal" />{benefitsOpen ? 'Hide benefits' : 'Reveal benefits'}
              </button>
              <div id="membership-benefits" hidden={!benefitsOpen}>
                <ul>
                  <li>Compare the access and terms published for each plan.</li>
                  <li>Check your membership status and validity in your account.</li>
                  <li>Present your Athlete Pass for venue staff to verify.</li>
                </ul>
              </div>
            </div>
        </div>
        <div className="pass-stage" data-parallax>
          <SportGeometry shape="orbit" className="pass-orbit" />
          <figure className="sample-pass">
            <div className="sample-pass-top"><Brand variant="footer" tone="light" /><span>Club access</span></div>
            <svg viewBox="0 0 360 210" preserveAspectRatio="none" aria-hidden="true">
              <path d="M-10 192 97 79Q115 62 148 62H370M-10 215 113 100Q131 83 166 83H370M15 221 131 121Q149 104 184 104H370" />
            </svg>
            <p>Athlete Pass</p>
            <figcaption>Illustrative pass · No access code</figcaption>
          </figure>
        </div>
      </div>
      <div className="membership-plan-stage">
        {near && <Suspense fallback={<p className="landing-status" role="status">Loading published plans…</p>}>
          <MembershipPreview />
        </Suspense>}
      </div>
    </div>
  </section>;
}

export function ClubGuide() {
  return <section className="landing-band" id="home-club" tabIndex={-1} aria-labelledby="home-club-heading">
    <div className="wrap">
      <LandingHeading id="home-club-heading" label="Equipment & events" title="Gear up. Show up.">
        Find what you need to play, then find people to play with.
      </LandingHeading>
      <div className="participation-grid">
        <article className="participation-gear" data-interactive="view">
          <figure className="landing-image">
            <img src="/media/sports-phase08/equipment.webp"
              srcSet="/media/sports-phase08/equipment-small.webp 480w, /media/sports-phase08/equipment.webp 1280w"
              sizes="(max-width: 760px) 94vw, 54vw" loading="lazy" decoding="async" width="1280" height="854"
              alt="Cricket, racket sport, boxing and swimming equipment arranged with football and basketball gear" />
            <figcaption>Illustrative equipment composition</figcaption>
            <SportGeometry shape="orbit" className="participation-geometry" />
          </figure>
          <div><p className="landing-meta">Equipment</p><h3>Ready for the session.</h3>
            <p>Browse gear by sport and check venue stock and availability before requesting a loan.</p>
            <LandingLink to="/equipment">Explore equipment</LandingLink>
          </div>
        </article>
        <article className="participation-event" data-interactive="view">
          <figure className="landing-image"><img src="/media/basketball-spotlight.webp" srcSet="/media/basketball-spotlight-small.webp 480w, /media/basketball-spotlight.webp 930w"
            sizes="(max-width: 760px) 94vw, 42vw" width="930" height="620" alt="" loading="lazy" decoding="async" />
            <figcaption>Illustrative basketball photography</figcaption>
            <SportGeometry shape="hoops" className="participation-geometry" /></figure>
          <div><p className="landing-meta">Club events</p><h3>Play together.</h3>
            <p>Discover club activities, check entry details and join a registration list or waitlist.</p>
            <LandingLink to="/events">Find events</LandingLink>
          </div>
        </article>
      </div>
    </div>
  </section>;
}

const business = {
  schedules: { label: 'Venue operations', heading: 'Keep the venue running.', copy: 'Review facility availability and reservations alongside the coaching schedule and club events.',
    rows: [['Facilities', 'Availability and reservations'], ['Programmes', 'Session schedule and enrolment'], ['Events', 'Capacity and registration']] },
  attendance: { label: 'People & equipment', heading: 'See who and what is ready.', copy: 'Assigned staff can check athletes in, finalize attendance, and manage equipment issue, returns and maintenance.',
    rows: [['Training roster', 'Check-in and attendance'], ['Equipment', 'Issue and return'], ['Maintenance', 'Availability and holds']] },
  commerce: { label: 'Membership & finance', heading: 'Keep access and payment records aligned.', copy: 'Manage memberships and orders, verify recorded offline payments and handle refunds through the authorized workflow.',
    rows: [['Memberships', 'Access and validity'], ['Offline payments', 'Recording and verification'], ['Refunds', 'Review and reconciliation']] },
  reports: { label: 'Reports', heading: 'Turn club records into useful reports.', copy: 'Authorized operators can filter analytics by period and venue, and export aggregate reports.',
    rows: [['Facility activity', 'Reservations and availability'], ['Participation', 'Training attendance and events'], ['Finance', 'Verified payments and refunds']] },
} as const;
type BusinessArea = keyof typeof business;

export function BusinessStory() {
  const [ref, near] = useNearSection();
  const { result } = useRequest(near ? 'preview' : '', loadClubPreview);
  const featured = result.state === 'ready' ? result.value?.clubs[0] : undefined;
  const [area, setArea] = useState<BusinessArea>('schedules');
  const panel = business[area];
  const choices = Object.entries(business).map(([key, item]) => [key as BusinessArea, item.label] as const);
  return <section ref={ref} className="landing-band operations-band" id="home-business" tabIndex={-1} aria-labelledby="business-heading">
    <div className="wrap">
      <LandingHeading id="business-heading" label="SportSync for venue teams" title="Built for the business of sport.">
        Discover where to play, or bring your own club onto SportSync.
      </LandingHeading>
      <div className="club-journeys">
        <article className="athlete-journey">
          <figure className="landing-image">
            <img src="/media/landing/kabaddi-action-small.webp" srcSet="/media/landing/kabaddi-action-small.webp 640w, /media/landing/kabaddi-action.webp 1440w"
              sizes="(max-width: 760px) 94vw, 38vw" width="1440" height="960" loading="lazy" decoding="async"
              alt="Kabaddi players competing on an indoor court" />
            <figcaption>Illustrative sports imagery</figcaption>
          </figure>
          <div>
            <p className="landing-meta">For athletes</p>
            <h3>Find your club.</h3>
            <p>Search clubs by location and sport, check availability and book. Explore coaching, memberships and events from the same account.</p>
            <LandingLink to="/clubs">Browse sports clubs</LandingLink>
            {featured && <div className="club-profile-preview">
              <p className="landing-meta">{featured.isSynthetic ? 'Demo club profile' : 'Published club profile'}</p>
              <h4>{featured.name}</h4>
              <p>{[featured.city, featured.locality].filter(Boolean).join(' · ')}</p>
              {featured.facilities[0] && <p>{featured.facilities[0].name}</p>}
              <LandingLink to={'/clubs/' + featured.slug}>View club profile</LandingLink>
            </div>}
          </div>
        </article>
        <article className="owner-journey">
          <p className="landing-meta">For club owners</p>
          <h3>Put your club on the map.</h3>
          <p>Set up your facilities, sports and schedules, then submit your club for approval. Approved owners can publish eligible events and manage their venue.</p>
          <div className="landing-actions">
            <LandingLink to="/for-clubs" primary>Register your club</LandingLink>
            <LandingLink to="/login?next=%2Faccount">Sign in to your workspace</LandingLink>
          </div>
          <LandingChoices label="Business capabilities" options={choices} value={area} onSelect={setArea} />
          <div className="landing-change operations-copy" key={area} aria-live="polite">
            <h4>{panel.heading}</h4><p>{panel.copy}</p>
          </div>
          <div className="operations-preview" aria-label="Illustrative operations interface">
            <div className="operations-preview-head"><Brand variant="compact" /><span>Club operations</span></div>
            <p className="landing-meta">Workspace preview</p>
            <dl className="landing-change" key={area}>{panel.rows.map(([term, detail]) => <div key={term}><dt>{term}</dt><dd>{detail}</dd></div>)}</dl>
          </div>
        </article>
      </div>
    </div>
  </section>;
}

export function CommunityStory() {
  return <section className="landing-band community-band" aria-labelledby="home-community-heading">
    <div className="wrap community-story">
      <div>
        <LandingHeading id="home-community-heading" label="The sporting community" title="Sport belongs to everyone.">
          Your first session, your regular game or your next competition. Find a way to play that fits where you are today.
        </LandingHeading>
        <LandingLink to="/sports">Discover a sport</LandingLink>
      </div>
      <figure className="landing-image">
        <picture>
          <source media="(max-width: 650px)" srcSet="/media/velocity/athletics-discovery-mobile.webp" />
          <img src="/media/velocity/athletics-discovery.webp" width="1200" height="800" loading="lazy" decoding="async"
            alt="An adaptive athlete and fellow runners training together on an Indian track" />
        </picture>
        <figcaption>Generated sports illustration</figcaption>
      </figure>
    </div>
  </section>;
}

export function LandingFinish() {
  return <section className="home-finish" aria-labelledby="home-finish-title">
    <div className="wrap home-finish-field">
      <svg viewBox="0 0 680 250" preserveAspectRatio="xMaxYMid slice" aria-hidden="true">
        <path d="M12 280 258 32Q274 16 300 16H710M70 280 291 57Q307 41 334 41H710M128 280 325 82Q342 65 367 65H710M186 280 359 106Q376 89 402 89H710M244 280 393 130Q410 113 436 113H710M302 280 427 154Q444 137 470 137H710" pathLength="1" />
      </svg>
      <h2 id="home-finish-title"><span className="cinematic-line">Your game. </span><span className="cinematic-line">Your journey. </span><em className="cinematic-line">Your SportSync.</em></h2>
      <div className="landing-actions"><LandingLink to="/facilities" primary>Find your arena</LandingLink>
        <Link className="text-link" to="/register">Create an account <Icon name="diagonal" size={17} /></Link>
      </div>
    </div>
  </section>;
}
