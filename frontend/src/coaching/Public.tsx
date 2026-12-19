import { useId, useState, type FormEvent, type ReactNode } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { Icon } from '../components/Icon';
import { coachArtwork } from './coachArtwork';
import { useRequest } from '../catalogue/useRequest';
import {
  coachingPath, levels, readCoaching, type Coach, type CoachDetail, type CoachDirectory, type Option,
  type Programme, type ProgrammeDirectory,
} from './api';
import './coaching.css';
import { PublicSchedule } from './Schedules';

const loadCoaches = (key: string, signal: AbortSignal) => readCoaching<CoachDirectory>('coaches/' + key, signal);
const loadProgrammes = (key: string, signal: AbortSignal) => readCoaching<ProgrammeDirectory>('programmes/' + key, signal);
const loadCoach = (key: string, signal: AbortSignal) => readCoaching<CoachDetail>('coaches/' + key + '/', signal);
const loadProgramme = (key: string, signal: AbortSignal) => readCoaching<{ programme: Programme }>('programmes/' + key + '/', signal);

type Filter = { name: string; label: string; options: [string, string][] };
const options = (values: Option[] = []): [string, string][] => values.map((item) => [item.slug, item.name]);
const experience = ({ experienceYears: years, isSynthetic }: Coach) =>
  years ? `${years} ${years === 1 ? 'year' : 'years'} coaching` : isSynthetic ? 'Demo coach' : 'Early-career coach';
const profilePath = (coach: { reference: string }) => '/coaches/' + coach.reference;
const programmesFor = (coach: Coach) => coachingPath('/programmes', { coach: coach.reference });

export function CoachingHero({ label, title, children, action }: {
  label: string; title: string; children?: ReactNode; action?: ReactNode;
}) {
  return <header className="coaching-hero"><div>
    <p className="eyebrow">{label}</p><h1>{title}</h1>{children && <p className="coaching-intro">{children}</p>}
  </div>{action && <div className="coaching-hero-action">{action}</div>}</header>;
}

export function CoachingFilters({ fields, placeholder, label = 'Catalogue filters' }: {
  fields: Filter[]; placeholder: string; label?: string;
}) {
  const [search, setSearch] = useSearchParams();
  const query = search.toString();
  const [draft, setDraft] = useState({ query, values: Object.fromEntries(search) });
  const values = draft.query === query ? draft.values : Object.fromEntries(search);
  if (draft.query !== query) setDraft({ query, values });
  function change(name: string, value: string) {
    setDraft({ query, values: { ...values, [name]: value } });
  }
  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setSearch(Object.fromEntries([...data].map(([key, value]) => [key, String(value).trim()]).filter(([, value]) => value)));
  }
  return <form className="coaching-filters" role="search" aria-label={label} onSubmit={apply}>
    <label>Search<input type="search" name="q" maxLength={120} value={values.q ?? ''}
      onChange={(event) => change('q', event.target.value)} placeholder={placeholder} /></label>
    {fields.map(({ name, label, options: choices }) => {
      const selected = values[name] ?? '';
      return <label key={name}>{label}<select name={name} value={selected} onChange={(event) => change(name, event.target.value)}>
        <option value="">All</option>
        {selected && !choices.some(([key]) => selected === key) && <option value={selected}>Current selection</option>}
        {choices.map(([key, title]) => <option key={key} value={key}>{title}</option>)}
      </select></label>;
    })}
    <button className="button">Apply filters</button>
    {search.size > 0 && <button className="button button--ghost" type="button" onClick={() => setSearch({})}>Clear filters</button>}
  </form>;
}

export function CoachingState({ result, retry }: {
  result: { state: 'loading' } | { state: 'error'; message: string }; retry: () => void;
}) {
  return result.state === 'loading' ? <p className="coaching-message" role="status">Loading coaching records…</p>
    : <div className="coaching-message"><p role="alert">{result.message}</p><button className="button button--ghost" onClick={retry}>Try again</button></div>;
}

function Portrait({ coach, priority = false }: { coach: Coach; priority?: boolean }) {
  const artwork = coachArtwork(coach);
  const [failed, setFailed] = useState<string>();
  const source = failed === artwork.image ? artwork.study : artwork.image;
  const loading = priority ? 'eager' : 'lazy';
  return <figure className="coach-image">
    {source ? <img src={source} srcSet={source === artwork.image ? artwork.srcSet : undefined}
      sizes={priority ? '(max-width: 760px) 94vw, 42vw' : '(max-width: 760px) 94vw, 400px'}
      alt={artwork.alt} loading={loading} decoding="async" style={{ objectPosition: artwork.position }}
      onError={() => setFailed(artwork.image)} />
      : <span className="coach-image-fallback">Portrait unavailable</span>}
    {coach.isSynthetic && <figcaption>Illustrative training imagery · Demo profile</figcaption>}
  </figure>;
}

function CoachCard({ coach }: { coach: Coach }) {
  const [expanded, setExpanded] = useState(false);
  const details = useId();
  return <article className="coach-card" data-sport={coach.primarySport.slug}>
    <h2 className="sr-only">{coach.displayName}</h2>
    <div className="coach-card-perspective">
      <div className="coach-card-body" data-expanded={expanded}>
        <div className="coach-face coach-front" inert={expanded} aria-hidden={expanded}>
          <Portrait coach={coach} />
          <div className="coach-front-copy">
            <p className="coaching-meta">{coach.primarySport.name} · {experience(coach)}</p>
            <p className="coach-name" aria-hidden="true">{coach.displayName}</p>
            <Link className="coaching-link" to={profilePath(coach)}>View profile <Icon name="diagonal" /></Link>
          </div>
        </div>
        <div className="coach-face coach-back" id={details} inert={!expanded} aria-hidden={!expanded}>
          <p className="coaching-meta">{coach.primarySport.name} · {experience(coach)}</p>
          {coach.isSynthetic && <p className="coaching-notice">{coach.qualifications.length ? 'Demo profile · Synthetic qualifications' : 'Demo profile'}</p>}
          <dl>
            {coach.specializations.length > 0 && <div><dt>Also coaches</dt><dd>{coach.specializations.map((item) => item.name).join(', ')}</dd></div>}
            <div><dt>Coaching focus</dt><dd>{coach.focus}</dd></div>
            {coach.qualifications.length > 0 && <div><dt>Qualifications</dt><dd>{coach.qualifications.slice(0, 2).map((item) => item.title).join(' · ')}</dd></div>}
            <div><dt>Venues</dt><dd>{coach.venues.map((item) => item.name).join(', ')}</dd></div>
          </dl>
          <div className="coaching-actions"><Link className="coaching-link" to={profilePath(coach)}>Full profile <Icon name="diagonal" /></Link>
            <Link className="coaching-link" to={programmesFor(coach)}>Find programmes <Icon name="arrow" /></Link></div>
        </div>
      </div>
    </div>
    <button className="coach-toggle" type="button" aria-expanded={expanded} aria-controls={details}
      aria-label={`${expanded ? 'Show portrait' : 'Show coaching details'} for ${coach.displayName}`}
      onClick={() => setExpanded((value) => !value)}>
      <span>{expanded ? 'Show portrait' : 'Show coaching details'}</span><span aria-hidden="true" className="coach-toggle-icon">↻</span>
    </button>
  </article>;
}

function ProgrammeCard({ programme }: { programme: Programme }) {
  return <article className="programme-card" data-sport={programme.sport.slug}>
    <p className="coaching-meta">{programme.sport.name} <span className="coaching-badge">{levels[programme.level]}</span></p>
    <h3><Link to={'/programmes/' + programme.reference}>{programme.name}</Link></h3>
    <p>{programme.description}</p>
    <p className="coaching-meta">{programme.venue.name}{programme.durationMinutes && ` · ${programme.durationMinutes} min`}</p>
    {programme.isSynthetic && <p className="coaching-notice">Demo programme</p>}
    <Link className="coaching-link" to={'/programmes/' + programme.reference} aria-label={`View ${programme.name}`}>Programme details <Icon name="diagonal" /></Link>
  </article>;
}

export function Coaches() {
  const [search] = useSearchParams();
  const { result, previous, retry } = useRequest(search.size ? '?' + search.toString() : '', loadCoaches);
  const data = result.state === 'ready' ? result.value : previous;
  return <div className="wrap coaching-page">
    <CoachingHero label="SportSync coaching" title="Find your coach" action={<Link className="button button--ghost"
      to={coachingPath('/programmes', { sport: search.get('sport') ?? '', venue: search.get('venue') ?? '' })}>
      Explore training programmes <Icon name="arrow" /></Link>}>
      Explore coaching approaches, specializations and training at your venue.
    </CoachingHero>
    <CoachingFilters placeholder="Coach name" fields={[
      { name: 'sport', label: 'Sport', options: options(data?.sports) },
      { name: 'venue', label: 'Venue', options: options(data?.venues) },
    ]} />
    {result.state === 'ready' ? result.value.results.length
      ? <div className="coach-grid" aria-label="Coach profiles">{result.value.results.map((coach) => <CoachCard key={coach.reference} coach={coach} />)}</div>
      : <p className="coaching-message" role="status">No coaches match these filters.</p> : <CoachingState result={result} retry={retry} />}
  </div>;
}

export function Programmes() {
  const [search] = useSearchParams();
  const { result, previous, retry } = useRequest(search.size ? '?' + search.toString() : '', loadProgrammes);
  const data = result.state === 'ready' ? result.value : previous;
  return <div className="wrap coaching-page">
    <CoachingHero label="SportSync training" title="Training programmes" action={<Link className="button button--ghost"
      to={coachingPath('/coaches', { sport: search.get('sport') ?? '', venue: search.get('venue') ?? '' })}>
      Find a coach <Icon name="arrow" /></Link>}>
      Choose a sport and skill level to explore what each programme covers.
    </CoachingHero>
    <CoachingFilters placeholder="Programme name or keyword" fields={[
      { name: 'sport', label: 'Sport', options: options(data?.sports) },
      { name: 'venue', label: 'Venue', options: options(data?.venues) },
      { name: 'coach', label: 'Coach', options: data?.coaches.map((coach) => [coach.reference, coach.displayName]) ?? [] },
      { name: 'level', label: 'Skill level', options: Object.entries(levels) },
    ]} />
    {result.state === 'ready' ? result.value.results.length
      ? <section className="coaching-section" aria-label="Catalogue results"><h2 className="sr-only">Catalogue results</h2>
        <div className="programme-grid">{result.value.results.map((programme) => <ProgrammeCard key={programme.reference} programme={programme} />)}</div>
      </section> : <p className="coaching-message" role="status">No programmes match these filters.</p> : <CoachingState result={result} retry={retry} />}
  </div>;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <section className="coaching-section"><h2>{title}</h2>{children}</section>;
}

export function CoachProfile() {
  const { reference = '' } = useParams();
  const { result, retry } = useRequest(reference, loadCoach);
  if (result.state !== 'ready') return <div className="wrap coaching-page"><Link className="coaching-link" to="/coaches">All coaches</Link>
    <CoachingState result={result} retry={retry} /></div>;
  const { coach, programmes } = result.value;
  const sports = [coach.primarySport, ...coach.specializations];
  return <div className="wrap coaching-page">
    <Link className="coaching-link coaching-return" to="/coaches">All coaches</Link>
    <div className="coach-profile-hero" data-sport={coach.primarySport.slug}>
      <Portrait key={coach.reference} coach={coach} priority />
      <div className="coach-profile-heading"><p className="eyebrow">{coach.primarySport.name} coach</p><h1>{coach.displayName}</h1>
        <p className="coaching-meta">{experience(coach)}</p>
        <p>{coach.focus}</p><Link className="button" to={programmesFor(coach)}>Explore programmes <Icon name="arrow" /></Link>
      </div>
    </div>
    <div className="coaching-columns">
      <div><Section title="Coaching biography"><p>{coach.biography}</p></Section>
        <Section title="Coaching philosophy"><blockquote>{coach.philosophy}</blockquote></Section></div>
      <aside>
        <Section title="Sports & specializations"><ul>{sports.map((sport) => <li key={sport.slug}><Link className="coaching-link" to={'/sports/' + sport.slug}>{sport.name}</Link></li>)}</ul></Section>
        <Section title="Venues"><ul>{coach.venues.map((venue) => <li key={venue.slug}><Link className="coaching-link" to={'/venues/' + venue.slug}>{venue.name}</Link></li>)}</ul></Section>
        {coach.qualifications.length > 0 && <Section title="Qualifications">
          {coach.isSynthetic && <p className="coaching-notice">Synthetic qualifications for demonstration.</p>}
          <ul>{coach.qualifications.map((item) => <li key={JSON.stringify(item)}>{item.title}{item.issuer && <span className="coaching-meta"> · {item.issuer}</span>}</li>)}</ul>
        </Section>}
      </aside>
    </div>
    <Section title="Training programmes">{programmes.length ? <div className="programme-grid">{programmes.map((programme) =>
      <ProgrammeCard key={programme.reference} programme={programme} />)}</div> : <p>No published programmes for this coach yet.</p>}</Section>
    <PublicSchedule kind="coaches" reference={coach.reference} />
  </div>;
}

export function ProgrammeDetail() {
  const { reference = '' } = useParams();
  const { result, retry } = useRequest(reference, loadProgramme);
  if (result.state !== 'ready') return <div className="wrap coaching-page"><Link className="coaching-link" to="/programmes">All programmes</Link>
    <CoachingState result={result} retry={retry} /></div>;
  const { programme } = result.value;
  return <div className="wrap coaching-page">
    <Link className="coaching-link coaching-return" to="/programmes">All programmes</Link>
    <div data-sport={programme.sport.slug}><CoachingHero label={programme.sport.name} title={programme.name}
      action={<p className="coaching-badge">{levels[programme.level]}</p>}>{programme.description}</CoachingHero></div>
    {programme.isSynthetic && <p className="coaching-notice coaching-demo">Synthetic programme for demonstration.</p>}
    <div className="coaching-columns">
      <div><Section title="Coaching objectives"><p>{programme.objectives}</p></Section>
        <Section title="Who it’s for"><p>{programme.audience}</p></Section>
        {programme.durationMinutes !== null && <Section title="Programme duration"><p>{programme.durationMinutes} minutes</p></Section>}</div>
      <aside><Section title="Coaches"><ul>{programme.coaches.map((coach) => <li key={coach.reference}>
        <Link className="coaching-link" to={profilePath(coach)}>{coach.displayName}</Link></li>)}</ul></Section>
        <Section title="Venue & facilities">
          <Link className="coaching-link" to={'/venues/' + programme.venue.slug}>{programme.venue.name}</Link>
          {programme.facilities.length > 0 && <ul>{programme.facilities.map((facility) => <li key={facility.slug}>
            <Link className="coaching-link" to={`/venues/${programme.venue.slug}/facilities/${facility.slug}`}>{facility.name}</Link></li>)}</ul>}
        </Section>
        <Section title="Sport"><Link className="coaching-link" to={'/sports/' + programme.sport.slug}>{programme.sport.name}</Link></Section>
      </aside>
    </div>
    <PublicSchedule kind="programmes" reference={programme.reference} />
  </div>;
}
