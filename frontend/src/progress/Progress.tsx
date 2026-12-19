import { authenticatedFetch } from '../identity/authenticatedFetch';
import { useRef, useState, type PointerEvent } from 'react';
import { Link, Navigate, useLocation } from 'react-router-dom';
import { PublicRequestError, useRequest } from '../catalogue/useRequest';
import { CoachingHero } from '../coaching/Public';
import { ScheduleError } from '../coaching/Schedules';
import { useIdentity } from '../identity/Session';
import { isCustomer } from '../reservations/api';
import './progress.css';

type Evidence = { session: string; date: string; programme: string; sport: string };
type Achievement = {
  slug: string; name: string; description: string; category: string; rarity: string; state: string;
  target: number; progress: number; earnedAt: string | null; evidence: Evidence[];
};
type Stats = { attendance: Record<string, number>; attended: number; sports: string[]; programmes: string[];
  longestStreak: number; weekly: [string, number][]; monthly: [string, number][] };
type Overview = { statistics: Stats; achievements: Achievement[]; memberships: { starts: string; ends: string; status: string }[];
  events: { event__title: string; event__reference: string; checked_in_at: string }[] };
type Activity = { results: { date: string; programme: string; sport: string; status: string }[]; next: number | null };
type Detail = { history: { kind: string; recorded_at: string; evidence: { count: number; sessions: Evidence[] } }[] };

async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await authenticatedFetch('/api/v1/progress/me/' + path, { signal, cache: 'no-store' });
  const data = await response.json().catch(() => undefined);
  if (!response.ok || !data) throw new PublicRequestError(data?.message ?? 'Progress is temporarily unavailable.');
  return data as T;
}
const overview = (_: string, signal: AbortSignal) => read<Overview>('', signal);
const activity = (cursor: string, signal: AbortSignal) => read<Activity>('timeline/?before=' + cursor, signal);
const evidence = (slug: string, signal: AbortSignal) => read<Detail>('achievements/' + slug + '/', signal);

function Badge({ item }: { item: Achievement }) {
  const symbol = item.category === 'Variety' ? 'M38 54h24M50 42v24M41 45l18 18m0-18L41 63' :
    item.category === 'Punctuality' ? 'M50 40v14l10 5M37 54a13 13 0 1 0 26 0a13 13 0 1 0 -26 0' :
    item.category === 'Consistency' ? 'M36 62h8V53h8V45h12' : 'M41 55l6 7 14-17';
  return <svg className="achievement-badge" viewBox="0 0 100 105" aria-hidden="true" focusable="false">
    <path className="badge-frame" d="M50 5 88 20v43L72 84 50 100 28 84 12 63V20Z" />
    <path d="M23 26 50 15l27 11v33L65 76 50 87 35 76 23 59Z" />
    <path d={symbol} /><path d="M31 32h15m8 0h15" />
  </svg>;
}

function AlbumRail({ items }: { items: Achievement[] }) {
  const [selected, select] = useState(0);
  const rail = useRef<HTMLDivElement>(null);
  const drag = useRef<{ id: number; start: number; left: number } | null>(null);
  const item = items[selected];
  function choose(index: number, focus = false) {
    const next = Math.max(0, Math.min(items.length - 1, index));
    select(next);
    const card = rail.current?.querySelectorAll('button')[next];
    if (card && rail.current) {
      rail.current.scrollTo({ left: card.offsetLeft - (rail.current.clientWidth - card.clientWidth) / 2,
        behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
      if (focus) card.focus({ preventScroll: true });
    }
  }
  function move(event: PointerEvent<HTMLDivElement>) {
    if (!drag.current || !event.buttons || !rail.current) return;
    const offset = event.clientX - drag.current.start;
    if (Math.abs(offset) < 6 && !event.currentTarget.hasPointerCapture(event.pointerId)) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    event.currentTarget.dataset.dragging = 'true';
    rail.current.scrollLeft = drag.current.left - offset;
  }
  if (!item) return <p>Achievement definitions will appear here when available.</p>;
  return <section aria-label="Achievement album">
    <div className="coaching-actions">
      <button className="button button--ghost" onClick={() => choose(selected - 1)} disabled={selected === 0}>Previous achievement</button>
      <button className="button button--ghost" onClick={() => choose(selected + 1)} disabled={selected === items.length - 1}>Next achievement</button>
    </div>
    <div className="album-rail" ref={rail}
      onPointerDown={(event) => {
        if (event.pointerType === 'mouse' && event.button === 0 && rail.current) {
          drag.current = { id: event.pointerId, start: event.clientX, left: rail.current.scrollLeft };
        }
      }} onPointerMove={move}
      onPointerUp={(event) => {
        if (event.currentTarget.hasPointerCapture(event.pointerId) && rail.current) {
          const centre = rail.current.scrollLeft + rail.current.clientWidth / 2;
          const cards = Array.from(rail.current.querySelectorAll('button'));
          const distance = (card: HTMLButtonElement) => Math.abs(centre - card.offsetLeft - card.clientWidth / 2);
          choose(cards.indexOf(cards.reduce((nearest, card) => distance(card) < distance(nearest) ? card : nearest)));
        }
        drag.current = null;
      }} onLostPointerCapture={(event) => { drag.current = null; delete event.currentTarget.dataset.dragging; }}
      onKeyDown={(event) => {
        const index = ({ ArrowLeft: selected - 1, ArrowRight: selected + 1, Home: 0, End: items.length - 1 })[event.key];
        if (index === undefined) return;
        event.preventDefault();
        choose(index, true);
      }}>
      {items.map((entry, index) => <button key={entry.slug} type="button" tabIndex={index === selected ? 0 : -1}
        aria-pressed={index === selected} data-rarity={entry.rarity} data-state={entry.state} onClick={() => choose(index)}>
        <Badge item={entry} /><strong>{entry.name}</strong><span>{entry.rarity} · {entry.state}</span>
      </button>)}
    </div>
    <div className="coaching-card album-detail" aria-live="polite">
      <h2>{item.name}</h2><p>{item.category} · {item.rarity} · {item.state}</p>
      <p>{item.description}</p>
      <label>{Math.min(item.progress, item.target)} of {item.target}
        <progress value={Math.min(item.progress, item.target)} max={item.target} />
      </label>
      {item.earnedAt && <p>First earned <time dateTime={item.earnedAt}>{item.earnedAt.slice(0, 10)}</time></p>}
      {item.evidence.length > 0 && <ul>{item.evidence.slice(0, 8).map((row) =>
        <li key={row.session}>{row.date} · {row.programme} · {row.sport}</li>)}</ul>}
      {item.earnedAt && <History key={item.slug} slug={item.slug} />}
    </div>
  </section>;
}

function History({ slug }: { slug: string }) {
  const { result, retry } = useRequest(slug, evidence);
  return <details><summary>Achievement history</summary>
    {result.state === 'ready' ? <ul>{result.value.history.map((entry) => <li key={entry.recorded_at}>
      {entry.recorded_at.slice(0, 10)} · {entry.kind} · {entry.evidence.count} qualifying
      <details><summary>Supporting records</summary><ul>{entry.evidence.sessions.map((row) =>
        <li key={row.session}>{row.date} · {row.programme}</li>)}</ul></details>
    </li>)}</ul> : result.state === 'error' ? <ScheduleError message={result.message} retry={retry} /> : <p role="status">Loading history…</p>}
  </details>;
}

function Timeline() {
  const [cursor, setCursor] = useState('');
  const { result, retry } = useRequest(cursor, activity);
  return <section className="coaching-card"><h2>Finalized training activity</h2>
    {result.state === 'ready' ? <>
      {result.value.results.length ? <ol>{result.value.results.map((row, index) =>
        <li key={index}>{row.date} · {row.programme} · {row.sport} · {row.status}</li>)}</ol> : <p>No finalized training activity yet.</p>}
      <div className="coaching-actions">
        {cursor && <button className="button button--ghost" onClick={() => setCursor('')}>Latest activity</button>}
        {result.value.next && <button className="button button--ghost" onClick={() => setCursor(String(result.value.next))}>Older activity</button>}
      </div>
    </> : result.state === 'error' ? <ScheduleError message={result.message} retry={retry} /> : <p role="status">Loading activity…</p>}
  </section>;
}

function Periods({ title, values }: { title: string; values: [string, number][] }) {
  const max = Math.max(1, ...values.map(([, count]) => count));
  return <section className="coaching-card"><h2>{title}</h2>
    {values.length ? <ul className="participation-chart">{values.map(([period, count]) =>
      <li key={period}><span>{period}</span><meter min={0} max={max} value={count} aria-label={period} /><strong>{count}</strong></li>)}</ul>
      : <p>No verified participation in this view yet.</p>}
  </section>;
}

function Hub({ collection, owner }: { collection: boolean; owner: string }) {
  const { result, retry } = useRequest(owner, overview);
  if (result.state !== 'ready') return result.state === 'error'
    ? <ScheduleError message={result.message} retry={retry} /> : <p role="status">Loading athlete progress…</p>;
  const { statistics, achievements, memberships, events } = result.value;
  if (collection) return <AlbumRail items={achievements} />;
  const earned = achievements.filter((item) => item.state === 'earned').sort((a, b) => (b.earnedAt ?? '').localeCompare(a.earnedAt ?? ''));
  return <div className="progress-stack">
    <section className="coaching-card"><h2>Training participation</h2>
      {statistics.attended === 0 && <p>Join a training session to begin. Your participation appears after the venue finalizes attendance.</p>}
      <dl className="progress-metrics">
        {[['Sessions attended', statistics.attended], ['On time', statistics.attendance.present], ['Late', statistics.attendance.late],
          ['Confirmed absences', statistics.attendance.absent], ['Excused absences', statistics.attendance.excused],
          ['Longest weekly streak', statistics.longestStreak]].map(([label, count]) =>
            <div key={label}><dt>{label}</dt><dd>{count}</dd></div>)}
      </dl>
      <p>{statistics.sports.length} sports · {statistics.programmes.length} programmes</p>
      {statistics.sports.length > 0 && <p>{statistics.sports.join(', ')}</p>}
      {statistics.programmes.length > 0 && <p>{statistics.programmes.join(', ')}</p>}
    </section>
    <div className="progress-columns"><Periods title="Weekly participation" values={statistics.weekly} />
      <Periods title="Monthly participation" values={statistics.monthly} /></div>
    <section className="coaching-card"><h2>Achievement milestones</h2>
      {earned.length > 0 && <ul>{earned.slice(0, 3).map((item) => <li key={item.slug}>{item.name} · {item.earnedAt?.slice(0, 10)}</li>)}</ul>}
      {achievements.find((item) => item.state === 'in progress') && <p>Next milestone: {
        achievements.find((item) => item.state === 'in progress')?.description}</p>}
      <Link to="/account/achievements">Browse achievement album</Link>
    </section>
    <Timeline />
    <section className="coaching-card"><h2>Verified event participation</h2>
      {events.length > 0 ? <ul>{events.map((event) => <li key={event.event__reference}>{event.event__title}</li>)}</ul>
        : <p>Completed events appear here after a staff check-in.</p>}
      <Link to="/account/events">My event registrations</Link>
    </section>
    {memberships.length > 0 && <section className="coaching-card"><h2>Membership journey</h2>
      <ul>{memberships.map((item, index) => <li key={index}>{item.starts.slice(0, 10)} to {item.ends.slice(0, 10)} · {item.status}</li>)}</ul>
    </section>}
  </div>;
}

export default function Progress() {
  const { pathname } = useLocation();
  const { session, loading, error, refresh } = useIdentity();
  const user = session?.user;
  const collection = pathname.endsWith('/achievements');
  if (!user && !loading && !error) return <Navigate replace to={'/login?next=' + encodeURIComponent(pathname)} />;
  if (user && !user.emailVerified) return <Navigate replace to="/verify-email" />;
  return <div className="wrap coaching-page progress-page">
    <CoachingHero label="Athlete account" title={collection ? 'Achievements' : 'Athlete Progress Hub'}
      action={<Link className="button button--ghost" to={collection ? '/account/progress' : '/account/achievements'}>
        {collection ? 'View participation' : 'View achievements'}</Link>} />
    {loading ? <p role="status">Checking account access…</p> : error ? <ScheduleError message={error} retry={() => void refresh()} />
      : user && isCustomer(user) ? <Hub collection={collection} owner={user.email} />
        : <p role="alert">A verified customer account is required.</p>}
  </div>;
}
