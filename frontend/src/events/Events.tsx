import { lazy, Suspense, useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation, useParams, useSearchParams } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { getEventArtwork, sportStudy } from '../catalogue/sportArtwork';
import { CoachingHero } from '../coaching/Public';
import { ScheduleError } from '../coaching/Schedules';
import { LoanConfirmation } from '../equipment/Equipment';
import { useIdentity } from '../identity/Session';
import { isCustomer } from '../reservations/api';
import { canUseEvents, displayTime, read, useWrite, type Options, type Page, type EventRecord, type RegistrationRow } from './api';
import './events.css';

const Staff = lazy(() => import('./StaffEvents'));
const catalogue = (key: string, signal: AbortSignal) =>
  read<Page<EventRecord> & { categories: Options; sports: Options; venues: Options }>('?' + key, signal);
const detail = (key: string, signal: AbortSignal) => read<{ event: EventRecord }>(key, signal);
const owned = (key: string, signal: AbortSignal) => key ? read<Page<RegistrationRow>>('me/?' + key, signal) : Promise.resolve(null);

export function EventTime({ record }: { record: EventRecord }) {
  return <p className="event-time"><time dateTime={record.startsAt}>{displayTime(record.startsAt, record.timeZone)}</time>
    {' to '}<time dateTime={record.endsAt}>{displayTime(record.endsAt, record.timeZone)}</time> · {record.timeZone}</p>;
}

function EventArt({ sport, priority = false }: { sport: EventRecord['sport']; priority?: boolean }) {
  const art = getEventArtwork(sport);
  return <figure className="event-art">
    <img src={art.src} srcSet={art.srcSet} sizes="(max-width: 700px) 94vw, (max-width: 1100px) 48vw, 42vw"
      width={1280} height={854} alt={art.alt} style={{ objectPosition: art.position }}
      loading={priority ? 'eager' : 'lazy'} decoding="async" onError={({ currentTarget }) => {
        const fallback = sportStudy(sport.slug);
        if (currentTarget.getAttribute('src') === fallback) return;
        currentTarget.removeAttribute('srcset');
        currentTarget.src = fallback;
        currentTarget.alt = 'Illustration for ' + sport.name;
      }} />
    <figcaption>Illustrative sports imagery</figcaption>
  </figure>;
}

function Browse() {
  const [params, setParams] = useSearchParams();
  const { result, previous, retry } = useRequest(params.toString(), catalogue);
  const options = result.state === 'ready' ? result.value : previous;
  function filter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new URLSearchParams();
    for (const [key, value] of new FormData(event.currentTarget)) if (value) fields.set(key, String(value));
    setParams(fields);
  }
  return <>
    <CoachingHero label="SportSync events" title="Find your next event" />
    <form key={params.toString()} className="coaching-filters" onSubmit={filter}>
      <label>Search events<input type="search" name="q" defaultValue={params.get('q') ?? ''} /></label>
      {([['Sport', 'sport', options?.sports], ['Venue', 'venue', options?.venues],
        ['Category', 'category', options?.categories]] as const).map(([label, name, entries]) =>
        <label key={name}>{label}<select name={name} value={params.get(name) ?? ''} onChange={(event) => {
          const next = new URLSearchParams(params); next.delete('offset');
          if (event.target.value) next.set(name, event.target.value); else next.delete(name);
          setParams(next);
        }}><option value="">All</option>
          {params.get(name) && !entries?.some(([value]) => value === params.get(name)) && <option value={params.get(name)!}>{params.get(name)}</option>}
          {entries?.map(([value, text]) => <option value={value} key={value}>{text}</option>)}</select></label>)}
      <label>Event date<input name="date" type="date" defaultValue={params.get('date') ?? ''} /></label>
      <button className="button button--ghost">Apply filters</button>
      {params.size > 0 && <button className="button button--ghost" type="button" onClick={() => setParams({})}>Clear filters</button>}
    </form>
    {result.state === 'error' ? <ScheduleError message={result.message} retry={retry} /> : result.state === 'loading'
      ? <p role="status">Loading events…</p> : <>
        {result.value.results.length === 0 && <p>No upcoming events match these filters.</p>}
        <div className="event-grid">{result.value.results.map((record) => <article key={record.reference} className="event-card">
          <EventArt sport={record.sport} />
          <div className="event-copy">
            <p className="coaching-badge">{record.categoryLabel}{record.featured ? ' · Featured' : ''}{record.synthetic ? ' · Demo event' : ''}</p>
            <h2><Link to={'/events/' + record.reference}>{record.title}</Link></h2>
            <p>{record.sport.name} · {record.venue.name}</p><EventTime record={record} />
            <p>{record.registrationStatus === 'open' ? `${record.available} places available` :
              record.registrationStatus === 'full' ? 'Full · Waitlist available' : 'Registration ' + record.registrationStatus}</p>
            {['open', 'full'].includes(record.registrationStatus) && <p>
              Registration closes <time dateTime={record.closesAt}>{displayTime(record.closesAt, record.timeZone)}</time> · {record.timeZone}
            </p>}
            <Link className="text-link" to={'/events/' + record.reference}>Event details<span className="sr-only"> for {record.title}</span></Link>
          </div>
        </article>)}</div>
        <div className="coaching-actions">
          {params.has('offset') && <button className="button button--ghost" onClick={() => {
            const next = new URLSearchParams(params); next.delete('offset'); setParams(next);
          }}>First page</button>}
          {result.value.next && <button className="button button--ghost" onClick={() => {
            const next = new URLSearchParams(params); next.set('offset', String(result.value.next)); setParams(next);
          }}>More events</button>}
        </div>
      </>}
  </>;
}

function Cancel({ row, csrf, done }: { row: RegistrationRow; csrf: string; done: () => void }) {
  const write = useWrite(csrf);
  return <LoanConfirmation label={row.status.startsWith('waitlist') ? 'Withdraw from waitlist' : 'Cancel registration'}
    title="Cancel event registration" error={write.error} disabled={write.busy} execute={async () => {
      const result = await write.run('me/' + row.reference + '/cancel/', {}, 'PATCH');
      if (result) done();
      return Boolean(result);
    }}><p>Your registration history remains available.</p></LoanConfirmation>;
}

function Status({ row }: { row: RegistrationRow }) {
  return <div><p className="coaching-badge">{row.status}</p>
    {row.position && <p>Waitlist position {row.position}</p>}
    {row.promotedAt && <p>Promoted from the waitlist · {displayTime(row.promotedAt, row.event.timeZone)}</p>}
    {row.checkedInAt && <p>Verified check-in · {displayTime(row.checkedInAt, row.event.timeZone)}</p>}
  </div>;
}

function Detail({ reference }: { reference: string }) {
  const { session } = useIdentity();
  const user = session?.user;
  const [revision, setRevision] = useState(0);
  const [notice, setNotice] = useState('');
  const path = reference + '/?revision=' + revision;
  const { result, retry } = useRequest(path, detail);
  const member = useRequest(isCustomer(user) ? 'event=' + reference + '&revision=' + revision : '', owned);
  const write = useWrite(session?.csrfToken ?? '');
  if (result.state !== 'ready') return result.state === 'error'
    ? <ScheduleError message={result.message} retry={retry} /> : <p role="status">Loading event…</p>;
  const record = result.value.event;
  const row = member.result.state === 'ready' ? member.result.value?.results[0] : undefined;
  const active = row && ['confirmed', 'waitlisted', 'waitlist closed'].includes(row.status);
  const full = record.registrationStatus === 'full';
  const open = full || record.registrationStatus === 'open';
  const label = full ? 'Join waitlist' : 'Register for event';
  const update = (message: string) => { setNotice(message); setRevision((value) => value + 1); };
  return <>
    <CoachingHero title={record.title} label={record.categoryLabel} action={<Link className="button button--ghost" to="/events">All events</Link>} />
    <div className="event-detail"><EventArt sport={record.sport} priority />
      <section className="coaching-card">
        <h2>{record.venue.name}</h2><p>{record.facility.name} · {record.sport.name}</p><EventTime record={record} />
        <p>{record.description}</p><p>Organizer · {record.organizer}</p>
        <p>{record.eligibility || 'Open to verified customer accounts.'}</p>
        {record.synthetic && <p>Synthetic demonstration event</p>}
      </section>
    </div>
    {notice && <p role="status">{notice}</p>}
    <section className="coaching-card">
      <h2>Free registration</h2>
      <p>{record.status === 'scheduled' ? 'Registration ' + record.registrationStatus : record.status}</p>
      {record.status === 'scheduled' && <p>{record.available} places available</p>}
      <dl><dt>Opens</dt><dd>{displayTime(record.opensAt, record.timeZone)}</dd>
        <dt>Closes</dt><dd>{displayTime(record.closesAt, record.timeZone)}</dd></dl>
      {row && <Status row={row} />}
      {row?.canCancel && <Cancel row={row} csrf={session?.csrfToken ?? ''} done={() => update('Registration cancelled.')} />}
      {open && !active && (isCustomer(user) ? member.result.state === 'ready' &&
        <LoanConfirmation label={label} title={label} error={write.error} disabled={write.busy} execute={async () => {
          const response = await write.run<{ registration: RegistrationRow }>('me/register/' + reference + '/', { waitlist: full });
          if (response) update(response.registration.status === 'confirmed' ? 'Registration confirmed.' : 'Joined waitlist.');
          return Boolean(response);
        }}><p>{full ? 'Available places are offered in queue order, subject to eligibility.' : 'A confirmed place reserves your time.'}</p></LoanConfirmation>
        : !user ? <Link to={'/login?next=' + encodeURIComponent('/events/' + reference)}>Sign in to register</Link>
          : <p>A verified customer account is required.</p>)}
      {member.result.state === 'error' && <ScheduleError message={member.result.message} retry={member.retry} />}
    </section>
  </>;
}

function History({ csrf }: { csrf: string }) {
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const { result, retry } = useRequest('offset=' + (offset || '') + '&revision=' + revision, owned);
  return <>
    <CoachingHero label="Athlete account" title="My events" action={<Link className="button button--ghost" to="/events">Browse events</Link>} />
    {revision > 0 && <p role="status">Registration cancelled.</p>}
    {result.state === 'error' ? <ScheduleError message={result.message} retry={retry} /> : result.state === 'loading'
      ? <p role="status">Loading registrations…</p> : <>
        {result.value?.results.length === 0 && <p>No event registrations yet.</p>}
        <div className="event-grid">{result.value?.results.map((row) => <article className="coaching-card" key={row.reference}>
          <h2>{row.event.status === 'archived' ? row.event.title : <Link to={'/events/' + row.event.reference}>{row.event.title}</Link>}</h2>
          <p>{row.event.venue.name} · {row.event.status}</p><EventTime record={row.event} /><Status row={row} />
          {row.canCancel && <Cancel row={row} csrf={csrf} done={() => setRevision((value) => value + 1)} />}
        </article>)}</div>
        {offset > 0 && <button className="button button--ghost" onClick={() => setOffset(0)}>Latest registrations</button>}
        {result.value?.next && <button className="button button--ghost" onClick={() => setOffset(result.value!.next!)}>Older registrations</button>}
      </>}
  </>;
}

export default function Events() {
  const { pathname } = useLocation();
  const { reference } = useParams();
  const { session, loading, error, refresh } = useIdentity();
  const user = session?.user;
  const staff = pathname.startsWith('/staff/');
  const privateRoute = staff || pathname.startsWith('/account/');
  if (privateRoute && !user && !loading && !error) return <Navigate replace to={'/login?next=' + encodeURIComponent(pathname)} />;
  if (privateRoute && user && !user.emailVerified) return <Navigate replace to="/verify-email" />;
  return <div className="wrap coaching-page events-page">
    {!privateRoute ? reference ? <Detail key={reference} reference={reference} /> : <Browse />
      : loading ? <p role="status">Checking event access…</p> : error ? <ScheduleError message={error} retry={() => void refresh()} />
        : user && session && (staff ? canUseEvents(user) : isCustomer(user)) ? staff
          ? <Suspense fallback={<p role="status">Loading event workspace…</p>}><Staff csrf={session.csrfToken} /></Suspense>
          : <History csrf={session.csrfToken} /> : <p role="alert">Your account does not have access to this event workspace.</p>}
  </div>;
}
