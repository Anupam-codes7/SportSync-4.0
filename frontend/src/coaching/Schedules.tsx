import { useRequest } from '../catalogue/useRequest';
import { Link } from 'react-router-dom';
import type { ReactNode } from 'react';
import { readCoaching, type CoachLink, type Option, type StaffOption } from './api';
import type { Availability } from './enrolmentApi';
import './schedule.css';

export type SessionStatus = 'draft' | 'scheduled' | 'cancelled' | 'completed';
export const sessionStatuses: Record<SessionStatus, string> = {
  draft: 'Draft', scheduled: 'Scheduled', cancelled: 'Cancelled', completed: 'Completed',
};
export type Session<O extends Option = Option> = {
  reference: string; programme: { reference: string; name: string }; batch: { name: string };
  venue: O; sport: O; facility: O; coaches: CoachLink[]; date: string; timeZone: string;
  localStartsAt: string; localEndsAt: string; durationMinutes: number; status: SessionStatus;
  timing: 'upcoming' | 'in_progress' | 'elapsed'; isSynthetic: boolean; updatedAt?: string; revision?: number; availability?: Availability;
};
export type StaffSession = Omit<Session<StaffOption>, 'batch' | 'coaches' | 'revision'> & {
  batch: { id: number; name: string }; coaches: (CoachLink & { id: number })[]; revision: number; cancellationReason: string;
};

const weekday = new Intl.DateTimeFormat('en-IN', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' });
export const dayLabel = (day: string) => weekday.format(new Date(day + 'T12:00:00Z'));
export function shiftDay(day: string, amount: number) {
  const date = new Date(day + 'T12:00:00Z');
  if (!Number.isFinite(date.getTime())) return day;
  date.setUTCDate(date.getUTCDate() + amount);
  const result = date.toISOString().slice(0, 10);
  return /^\d{4}-\d{2}-\d{2}$/.test(result) ? result : day;
}
export function intervalLabel(start: string, end: string) {
  const nextDay = start.slice(0, 10) !== end.slice(0, 10);
  return `${start.slice(11, 16)}–${end.slice(11, 16)}${nextDay ? ' (' + dayLabel(end.slice(0, 10)) + ')' : ''}`;
}
const sessionLabel = (session: Session) => session.status === 'scheduled' && session.timing !== 'upcoming'
  ? (session.timing === 'elapsed' ? 'Elapsed · awaiting confirmation' : 'In progress') : sessionStatuses[session.status];

export function SessionCard({ session, select, children }: { session: Session; select?: () => void; children?: ReactNode }) {
  return <article className="schedule-card" data-sport={session.sport.slug} data-status={session.status}>
    <p className="coaching-meta"><time dateTime={session.localStartsAt}>{dayLabel(session.date)}</time> · {intervalLabel(session.localStartsAt, session.localEndsAt)}</p>
    <h3>{select ? <button type="button" className="schedule-card-title" onClick={select}>{session.programme.name}</button> : session.programme.name}</h3>
    <p>{session.batch.name} · {session.durationMinutes} min</p>
    <p>{session.facility.name} · {session.venue.name}</p>
    <p>{session.coaches.map((coach) => coach.displayName).join(', ')}</p>
    <p className="coaching-meta">{session.timeZone}</p>
    <div className="schedule-card-meta"><span className="coaching-badge">{sessionLabel(session)}</span>
      {session.isSynthetic && <span className="coaching-notice">Demo session</span>}
      {(session.revision ?? 1) > 1 && <span className="coaching-notice">Schedule updated</span>}</div>
    {children}
  </article>;
}

const publicSchedule = (key: string, signal: AbortSignal) => readCoaching<{ results: Session[] }>(key + '/schedule/', signal);
const mySchedule = (_key: string, signal: AbortSignal) => readCoaching<{ upcoming: Session[]; history: Session[] }>('me/sessions/', signal);

export function PublicSchedule({ kind, reference }: { kind: 'coaches' | 'programmes'; reference: string }) {
  const { result, retry } = useRequest(kind + '/' + reference, publicSchedule);
  return <section className="coaching-section"><h2>Upcoming training sessions</h2>
    {result.state === 'loading' && <p role="status">Loading the training schedule…</p>}
    {result.state === 'error' && <ScheduleError message={result.message} retry={retry} />}
    {result.state === 'ready' && (result.value.results.length ? <>
      <div className="schedule-cards">{result.value.results.map((session) => <SessionCard key={session.reference} session={session}>
        {session.availability && <p className="coaching-meta">{availabilityLabel(session.availability)}</p>}
        <Link className="coaching-link" to={'/training/sessions/' + session.reference} aria-label={'Session details for ' + session.programme.name + ' on ' + dayLabel(session.date)}>Session details</Link>
      </SessionCard>)}</div>
    </> : <p>No published upcoming sessions.</p>)}
  </section>;
}

export function ScheduleError({ message, retry }: { message: string; retry: () => void }) {
  return <div className="coaching-message"><p role="alert">{message}</p><button type="button" className="button button--ghost" onClick={retry}>Try again</button></div>;
}

export function OwnSchedule() {
  const { result, retry } = useRequest('', mySchedule);
  if (result.state === 'loading') return <p role="status">Loading your sessions…</p>;
  if (result.state === 'error') return <ScheduleError message={result.message} retry={retry} />;
  return <>{(['upcoming', 'history'] as const).map((group) => <section key={group} className="coaching-section">
    <h2>{group === 'upcoming' ? 'Upcoming and in-progress sessions' : 'Session history'}</h2>
    {result.value[group].length ? <div className="schedule-cards">{result.value[group].map((session) => <SessionCard key={session.reference} session={session}>
      <Link className="coaching-link" to={'/account/coaching/rosters/' + session.reference}>Participant roster</Link>
    </SessionCard>)}</div>
      : <p>{group === 'upcoming' ? 'No upcoming assigned sessions.' : 'No historical sessions.'}</p>}
  </section>)}</>;
}

export function availabilityLabel(availability: Availability) {
  if (availability.capacity === null) return 'Enrolment capacity pending';
  if (!availability.open) return 'Enrolment closed';
  if (!availability.availableSeats) return 'Full · Waitlist open';
  const count = availability.availableSeats;
  return `${count} ${count === 1 ? 'seat' : 'seats'} available of ${availability.capacity}`;
}
