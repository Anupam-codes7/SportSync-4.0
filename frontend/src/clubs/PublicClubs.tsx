import { Link, useParams, useSearchParams } from 'react-router-dom';
import { getCatalogue } from '../catalogue/data';
import { useRequest } from '../catalogue/useRequest';
import { facilityTypes } from '../facilities/data';
import { Icon } from '../components/Icon';
import { clubRequest, type Club } from './api';
import './clubs.css';

export const loadSports = (_: string, signal: AbortSignal) => getCatalogue(new URLSearchParams(), signal);
const loadClubs = (query: string, signal: AbortSignal) =>
  clubRequest<{ clubs: Club[]; count: number; next: string | null }>('clubs/?' + query, { signal });
const loadClub = (query: string, signal: AbortSignal) => clubRequest<Club>('clubs/' + query, { signal });

export function ClubHeading({ title, eyebrow, children }: { title: string; eyebrow: string; children?: React.ReactNode }) {
  return <header className="clubs-heading">
    <p className="eyebrow">{eyebrow}</p><h1>{title}</h1>{children && <p>{children}</p>}
  </header>;
}

export function RequestNotice({ message, retry }: { message: string; retry: () => void }) {
  return <div className="clubs-notice"><p role="alert">{message}</p><button className="button button--ghost" onClick={retry}>Try again</button></div>;
}

export function ClubPhoto({ club, priority = false }: { club?: Club; priority?: boolean }) {
  return <figure className="club-photo">
    {club?.images.cover ? <img src={club.images.cover.url} alt={club.images.cover.alt} loading={priority ? 'eager' : 'lazy'} /> : <>
      <img src="/media/landing/arena-interior-small.webp" alt="Indoor sports courts" loading={priority ? 'eager' : 'lazy'} />
      <figcaption>Sports facility illustration</figcaption>
    </>}
  </figure>;
}

function ClubSports({ sports }: { sports: Club['sports'] }) {
  return sports.length > 0 && <ul className="club-sports" aria-label="Supported sports">
    {sports.map(sport => <li key={sport.slug}>{sport.name}</li>)}
  </ul>;
}

export function ForClubs() {
  return <div className="wrap clubs-page">
    <div className="club-business">
      <div>
        <ClubHeading title="Your club. Your game. Your growth." eyebrow="SportSync for business">
          Connect your sporting facilities with athletes and manage your club from one platform.
        </ClubHeading>
        <div className="club-actions">
          <Link className="button" to="/club-owner">Register your club <Icon name="diagonal" /></Link>
          <Link className="button button--ghost" to="/login?next=%2Fclub-owner">Sign in to manage your club</Link>
        </div>
      </div>
      <ClubPhoto />
    </div>
    <div className="club-grid capability-grid">
      {[
        ['Get discovered', 'Publish a club profile and help athletes find the sports and facilities you offer.'],
        ['Run your venue', 'Manage facility schedules and availability, and see upcoming reservations.'],
        ['Grow participation', 'Use the existing workflows for coaching, programmes, equipment and events.'],
        ['Track operations', 'Use venue-scoped reports and manage existing membership and offline settlement workflows.'],
      ].map(([title, body]) => <section className="club-card" key={title}><h2>{title}</h2><p>{body}</p></section>)}
    </div>
  </div>;
}

export function ClubDirectory() {
  const [params, setParams] = useSearchParams();
  const { result, retry } = useRequest(params.toString(), loadClubs);
  const sports = useRequest('', loadSports).result;
  const advance = (offset: number) => {
    const next = new URLSearchParams(params);
    if (offset) next.set('offset', String(offset)); else next.delete('offset');
    setParams(next);
  };
  const offset = Number(params.get('offset')) || 0;
  return <div className="wrap clubs-page club-directory">
    <ClubHeading title="Find your club." eyebrow="Sports club marketplace">
      Discover published clubs and find a facility for your sport.
    </ClubHeading>
    <form className="club-filters" role="search" aria-label="Find clubs" key={params.toString()} onSubmit={(event) => {
      event.preventDefault();
      const filters = new URLSearchParams();
      for (const [key, value] of new FormData(event.currentTarget)) if (value) filters.set(key, String(value));
      setParams(filters);
    }}>
      <label>Club name<input type="search" name="q" defaultValue={params.get('q') ?? ''} /></label>
      <label>City<input name="city" defaultValue={params.get('city') ?? ''} /></label>
      <label>Locality<input name="locality" defaultValue={params.get('locality') ?? ''} /></label>
      <label>Sport<select name="sport" defaultValue={params.get('sport') ?? ''}>
        <option value="">All sports</option>
        {sports.state === 'ready' && sports.value.sports.map((sport) => <option key={sport.slug} value={sport.slug}>{sport.name}</option>)}
      </select></label>
      <label>Facility type<select name="type" defaultValue={params.get('type') ?? ''}>
        <option value="">All facilities</option>{facilityTypes.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
      </select></label>
      <button className="button">Search clubs</button>
    </form>
    {result.state === 'loading' && <div className="club-loading"><p role="status">Loading clubs…</p></div>}
    {result.state === 'error' && <RequestNotice message={result.message} retry={retry} />}
    {result.state === 'ready' && <>
      <p className="club-result-count" role="status">{result.value.count
        ? `${result.value.count} ${result.value.count === 1 ? 'club' : 'clubs'}`
        : 'No clubs match these filters.'}</p>
      {result.value.clubs.length === 0 && ['q', 'city', 'locality', 'sport', 'type'].some(key => params.has(key)) &&
        <button className="button button--ghost" onClick={() => setParams({})}>Clear filters</button>}
      <div className="club-grid club-listings">{result.value.clubs.map((club, index) => <article className="club-card club-listing" key={club.slug}>
        <ClubPhoto club={club} priority={index === 0} />
        <div>{club.isSynthetic && <p className="club-status">Demo club</p>}
          <h2>{club.name}</h2>
          <p className="club-muted">{[club.locality, club.city].filter(Boolean).join(' · ')}</p>
          <ClubSports sports={club.sports} />
          {club.facilities.length > 0 && <p className="club-preview"><strong>Facility preview</strong> {club.facilities.map(facility => facility.name).join(', ')}</p>}
          <Link className="button button--ghost" to={'/clubs/' + club.slug}>View club <span className="sr-only">{club.name}</span><Icon name="diagonal" /></Link>
        </div>
      </article>)}</div>
      <div className="club-actions">
        {offset > 0 && <button className="button button--ghost" onClick={() => advance(Math.max(0, offset - 24))}>Previous page</button>}
        {result.value.next && <button className="button button--ghost" onClick={() => advance(offset + 24)}>Next page</button>}
      </div>
    </>}
  </div>;
}

export function ClubPublicProfile() {
  const { slug = '' } = useParams();
  const [params, setParams] = useSearchParams();
  const offset = Number(params.get('offset')) || 0;
  const { result, retry } = useRequest(encodeURIComponent(slug) + '/?offset=' + offset, loadClub);
  if (result.state === 'loading') return <div className="wrap clubs-page"><div className="club-loading"><p role="status">Loading club…</p></div></div>;
  if (result.state === 'error') return <div className="wrap clubs-page"><RequestNotice message={result.message} retry={retry} /><Link to="/clubs">Browse all clubs</Link></div>;
  const club = result.value;
  return <div className="wrap clubs-page">
    <Link className="text-link" to="/clubs">All clubs</Link>
    <div className="club-business club-profile">
      <div>
        {club.images.logo && <img className="club-logo" src={club.images.logo.url} alt={club.images.logo.alt} />}
        <ClubHeading eyebrow={club.isSynthetic ? 'Demo sports club' : 'Sports club'} title={club.name}>{club.description}</ClubHeading>
        <p>{[club.address, club.locality, club.city, club.state, club.pin, club.country].filter(Boolean).join(', ')}</p>
        <ClubSports sports={club.sports} />
        {club.facilities.length > 0 && <a className="button" href="#club-facilities">Explore facilities <Icon name="diagonal" /></a>}
        <div className="club-actions">{club.email && <a className="text-link" href={'mailto:' + club.email}>Email club</a>}
          {club.phone && <a className="text-link" href={'tel:' + club.phone.replace(/[^\d+]/g, '')}>{club.phone}</a>}</div>
      </div>
      <ClubPhoto club={club} priority />
    </div>
    <section className="club-section" aria-labelledby="club-facilities">
      <h2 id="club-facilities" tabIndex={-1}>Published facilities</h2>
      {club.facilities.length === 0 && <p>No published facilities are listed on this page.</p>}
      <div className="club-grid">{club.facilities.map(facility => <article className="club-card" key={facility.slug}>
        {facility.image && <img className="club-facility-photo" src={facility.image} alt={facility.imageAlt ?? ''} loading="lazy" />}
        <h3>{facility.name}</h3>
        <p>{facilityTypes.find(([id]) => id === facility.type)?.[1] ?? 'Facility'} · {club.city}</p>
        {facility.sports?.length ? <p>{facility.sports.map(sport => sport.name).join(', ')}</p> : null}
        {facility.operatingHours?.length ? <details>
          <summary>Regular opening hours</summary>
          <ul>{facility.operatingHours.map(({ weekday, opensMinute, closesMinute }) => <li key={weekday + '-' + opensMinute}>
            {weekdayNames[weekday]} {clockTime(opensMinute)}–{clockTime(closesMinute)}
          </li>)}</ul>
        </details> : null}
        <Link className="button" to={'/venues/' + club.slug + '/facilities/' + facility.slug + '/book'}
          aria-label={'Check availability for ' + facility.name}>Check availability</Link>
      </article>)}</div>
      <div className="club-actions">{offset > 0 && <button className="button button--ghost" onClick={() => setParams({ offset: String(Math.max(0, offset - 24)) })}>Previous facilities</button>}
        {club.next && <button className="button button--ghost" onClick={() => setParams({ offset: String(offset + 24) })}>More facilities</button>}</div>
      <div className="club-actions">
        <Link className="text-link" to={'/events?venue=' + club.slug}>Club events</Link>
        <Link className="text-link" to={'/programmes?venue=' + club.slug}>Training programmes</Link>
        <Link className="text-link" to={'/coaches?venue=' + club.slug}>Coaches</Link>
        <Link className="text-link" to={'/memberships?venue=' + club.slug}>Membership plans</Link>
        <Link className="text-link" to={'/equipment?venue=' + club.slug}>Equipment</Link>
      </div>
    </section>
  </div>;
}

const weekdayNames = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

function clockTime(minutes: number) {
  return String(Math.floor(minutes / 60)).padStart(2, '0') + ':' + String(minutes % 60).padStart(2, '0');
}
