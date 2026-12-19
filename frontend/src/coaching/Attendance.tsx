import { useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link, Navigate, useLocation, useParams, useSearchParams } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { useIdentity } from '../identity/Session';
import { IdentityError } from '../identity/api';
import { isCustomer } from '../reservations/api';
import { canManageCoaching, coachingPath, isCoach, readCoaching } from './api';
import { attendanceLabels, canUseDesk, type AttendanceBoard, type AttendanceHistory, type AttendanceStatus,
  type Participant, type Roster, type Timing } from './attendanceApi';
import { useEnrolmentMutation } from './enrolmentApi';
import { CoachingHero } from './Public';
import { dayLabel, ScheduleError, SessionCard } from './Schedules';
import './training.css';
import './attendance.css';

const staff = 'staff/attendance/';
const loadBoard = (path: string, signal: AbortSignal) => readCoaching<AttendanceBoard>(path, signal);
const loadRoster = (path: string, signal: AbortSignal) => readCoaching<Roster>(path, signal);
const loadHistory = (_: string, signal: AbortSignal) => readCoaching<AttendanceHistory>('training/attendance/', signal);
const statuses = Object.entries(attendanceLabels).filter(([value]) => value !== 'unmarked');

function Feedback({ error }: { error?: IdentityError }) {
  if (!error) return null;
  const details = Object.values(error.fields).flat().join(' ');
  return <p role="alert">{error.message}{details ? ' ' + details : ''}</p>;
}

function Filters({ values, change, options }: {
  values: URLSearchParams; change: (key: string, value: string) => void; options: AttendanceBoard['filters'];
}) {
  return <>{([
    ['programme', 'Programme', options.programmes], ['sport', 'Sport', options.sports], ['coach', 'Coach', options.coaches],
  ] as const).map(([key, label, entries]) => <label key={key}>{label}<select value={values.get(key) ?? ''} onChange={(event) => change(key, event.target.value)}>
    <option value="">All</option>
    {Object.entries(entries).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
  </select></label>)}</>;
}

function Board({ base, desk }: { base: string; desk: boolean }) {
  const [params, setParams] = useSearchParams();
  const mode = desk ? 'desk' : 'review';
  const request = useRequest(coachingPath(staff, { ...Object.fromEntries(params), mode }), loadBoard);
  const data = request.result.state === 'ready' ? request.result.value : request.previous;
  function change(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (key === 'venue' || key === 'date') ['programme', 'sport', 'coach'].forEach((key) => next.delete(key));
    if (value) next.set(key, value); else next.delete(key);
    setParams(next);
  }
  const back = base.startsWith('/account') ? '/account/coaching' : desk ? '/account' : '/staff/coaching/schedule';
  return <>
    <CoachingHero label={desk ? 'Venue reception' : 'SportSync operations'} title={desk ? 'Smart check-in' : 'Attendance review'} />
    <Link className="coaching-link" to={back}>{desk ? 'Account' : 'Back to coaching schedule'}</Link>
    {(data || request.result.state === 'loading') && <div className="schedule-controls" aria-label="Attendance session filters">
      <label>Venue<select value={params.get('venue') ?? ''} onChange={(event) => change('venue', event.target.value)}>
        <option value="">All authorized venues</option>
        {data?.venues.map((venue) => <option key={venue.slug} value={venue.slug}>{venue.name}</option>)}
      </select></label>
      {!desk && <>
        <label>Session date<input type="date" value={params.get('date') ?? ''} onChange={(event) => change('date', event.target.value)} /></label>
        {data && <Filters values={params} change={change} options={data.filters} />}
      </>}
    </div>}
    <h2>{desk || !params.get('date') ? 'Today’s sessions' : 'Selected sessions'}</h2>
    <p className="coaching-meta">Venue-local dates</p>
    {request.result.state === 'loading' && <p role="status">Loading attendance sessions…</p>}
    {request.result.state === 'error' && <ScheduleError message={request.result.message} retry={request.retry} />}
    {request.result.state === 'ready' && (request.result.value.sessions.length ? <div className="schedule-cards">
      {request.result.value.sessions.map((session) => <SessionCard key={session.reference} session={session}>
        <Link className="coaching-link" to={base + '/' + session.reference + (params.size ? '?' + params : '')}>
          {desk ? 'Open check-in' : 'Open attendance roster'}</Link>
      </SessionCard>)}</div> : <p className="coaching-message">No sessions match this selection.</p>)}
  </>;
}

const clock = (value: string) => value.slice(11, 16);
function TimingNote({ timing }: { timing: Timing }) {
  const message = timing.classification === 'early' ? 'Check-in has not opened yet'
    : timing.classification === 'closed' ? 'Check-in closed'
      : timing.classification === 'present' ? 'On-time check-in open' : 'Late check-in open';
  return <div className="attendance-timing">
    <strong>{message}</strong>
    <p>Opens <time dateTime={timing.opensAt}>{dayLabel(timing.opensAt.slice(0, 10))} {clock(timing.opensAt)}</time>
      {' · On time through '}{clock(timing.onTimeUntil)}{' · Closes '}{clock(timing.closesAt)}</p>
  </div>;
}

function CheckIn({ roster, path, csrf, changed }: { roster: Roster; path: string; csrf: string; changed: (message: string) => void }) {
  const [source, setSource] = useState<'email' | 'token'>('email');
  const [lookup, setLookup] = useState<{ participant: Participant; timing: Timing; eligible: boolean; source: string; proof: string | null }>();
  const find = useEnrolmentMutation(csrf);
  const save = useEnrolmentMutation(csrf);
  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const value = new FormData(form).get(source);
    setLookup(undefined);
    save.clear();
    if (source === 'token') form.reset();
    const result = await find.run<NonNullable<typeof lookup>>(path + 'lookup/', 'POST', { [source]: value }, false);
    if (result) setLookup(result);
  }
  async function check() {
    if (!lookup?.proof) return;
    const result = await save.run<{ attendance: Participant['attendance'] }>(path + 'check-in/', 'POST',
      { enrolment: lookup.participant.enrolment, proof: lookup.proof }, false);
    if (!result) return;
    const label = attendanceLabels[result.attendance.status];
    setLookup({ ...lookup, eligible: false, proof: null, participant: { ...lookup.participant, attendance: result.attendance } });
    changed('Check-in recorded as ' + label.toLowerCase() + '.');
  }
  return <section className="training-panel"><h2>Participant lookup</h2>
    <form className="training-form" onSubmit={(event) => void search(event)}>
      <label>Lookup method<select disabled={find.busy || save.busy} value={source} onChange={(event) => {
        setSource(event.target.value as typeof source); setLookup(undefined); find.clear(); save.clear();
      }}><option value="email">Manual email lookup</option><option value="token">Athlete Pass verification code</option></select></label>
      <label>{source === 'email' ? 'Customer email' : 'Athlete Pass verification code'}
        <input key={source} disabled={find.busy || save.busy} type={source === 'email' ? 'email' : 'password'} name={source}
          autoComplete="off" required maxLength={source === 'email' ? 254 : 128} onChange={() => setLookup(undefined)} />
      </label>
      <div><button className="button button--ghost" disabled={find.busy || save.busy}>Find confirmed participant</button></div>
    </form>
    <Feedback error={find.error} /><Feedback error={save.error} />
    {lookup && <div className="attendance-lookup-result">
      <h3>{lookup.participant.name}</h3>
      <p>Confirmed enrolment · {lookup.source === 'athlete_pass' ? 'Athlete Pass verified' : 'Email matched'}</p>
      <TimingNote timing={lookup.timing} />
      <AttendanceBadge item={lookup.participant.attendance} />
      {lookup.eligible && !roster.finalization && <button type="button" className="button" onClick={() => void check()} disabled={save.busy}>Check in</button>}
      {lookup.participant.attendance.status !== 'unmarked' && <p>Attendance already recorded.</p>}
    </div>}
  </section>;
}

function AttendanceBadge({ item }: { item: Participant['attendance'] }) {
  return <div className="attendance-decision"><span className="coaching-badge" data-attendance={item.status}>{attendanceLabels[item.status]}</span>
    {item.localCheckedInAt && <time className="coaching-meta" dateTime={item.localCheckedInAt}>{clock(item.localCheckedInAt)} venue time</time>}
  </div>;
}

function Summary({ values }: { values: Roster['summary'] }) {
  return <dl className="attendance-counts">
    {([['confirmed', 'Confirmed'], ...Object.entries(attendanceLabels), ['historicalRecorded', 'Retained records']] as const)
      .map(([name, label]) => <div key={name}><dt>{label}</dt><dd>{values[name as keyof typeof values]}</dd></div>)}
  </dl>;
}

function AdminDialog({ title, label, children, csrf, path, method, saved, payload }: {
  title: string; label: string; children: ReactNode; csrf: string; path: string; method: 'POST' | 'PATCH';
  saved: () => void; payload: (data: FormData) => object;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const back = useRef<HTMLButtonElement>(null);
  const [authError, setAuthError] = useState('');
  const [authBusy, setAuthBusy] = useState(false);
  const { post } = useIdentity();
  const mutation = useEnrolmentMutation(csrf);
  const busy = authBusy || mutation.busy;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const secret = form.elements.namedItem('password') as HTMLInputElement;
    secret.value = '';
    setAuthError('');
    mutation.clear();
    setAuthBusy(true);
    try {
      await post('reauthenticate/', { password: data.get('password') });
      const value = await mutation.run(path, method, payload(data), false);
      if (value) { dialog.current?.close(); form.reset(); saved(); }
    } catch (error) {
      setAuthError(error instanceof IdentityError ? error.message : 'Password confirmation is unavailable.');
      secret.focus();
    } finally {
      setAuthBusy(false);
    }
  }
  return <>
    <button type="button" className="button button--ghost" onClick={() => {
      setAuthError(''); mutation.clear(); dialog.current?.showModal(); back.current?.focus();
    }}>{label}</button>
    <dialog ref={dialog} className="training-dialog" aria-label={title} onCancel={(event) => { if (busy) event.preventDefault(); }}>
      <form onSubmit={(event) => void submit(event)}>
        <h2>{title}</h2>{children}
        <label>Confirm your password<input name="password" type="password" required maxLength={512} autoComplete="current-password" /></label>
        {authError && <p role="alert">{authError}</p>}<Feedback error={mutation.error} />
        <div className="coaching-actions">
          <button ref={back} type="button" className="button button--ghost" disabled={busy} onClick={() => dialog.current?.close()}>Back</button>
          <button className="button" disabled={busy}>{busy ? 'Saving…' : 'Confirm'}</button>
        </div>
      </form>
    </dialog>
  </>;
}

function Audit({ row }: { row: Participant }) {
  if (!row.events?.length) return null;
  return <details><summary>Audit history</summary><ol className="training-events">{row.events.map((event, index) =>
    <li key={event.at + index}><strong>{attendanceLabels[event.previousStatus]} → {attendanceLabels[event.status]}</strong>
      <p>{event.actor} · <time dateTime={event.at}>{event.at.slice(0, 16).replace('T', ' ')} UTC</time></p>
      {event.reason && <p>{event.reason}</p>}</li>)}</ol></details>;
}

function ParticipantRoster({ roster, path, csrf, changed }: { roster: Roster; path: string; csrf: string; changed: (message: string) => void }) {
  const mutation = useEnrolmentMutation(csrf);
  const [selection, select] = useState<string[]>([]);
  const unfinalized = !roster.finalization && roster.session.status !== 'cancelled';
  const classification = roster.timing.classification;
  const bulk = unfinalized && roster.timing.ended;
  const selected = selection.filter((id) => roster.participants.some((row) =>
    row.enrolment === id && row.confirmed && row.attendance.status === 'unmarked'));
  async function record(enrolments: string[], status: AttendanceStatus) {
    const saved = await mutation.run<{ recorded: number }>(path + 'mark/', 'POST', { enrolments, status }, false);
    if (saved) { select([]); changed(`Attendance recorded for ${saved.recorded} ${saved.recorded === 1 ? 'participant' : 'participants'}.`); }
  }
  return <section className="coaching-section"><h2>Participant attendance</h2>
    <Feedback error={mutation.error} />
    {bulk && <div className="coaching-actions">
      <button type="button" className="button button--ghost" disabled={!selected.length || mutation.busy}
        onClick={() => void record(selected, 'absent')}>Mark selected absent</button>
      <button type="button" className="button button--ghost" disabled={!selected.length || mutation.busy}
        onClick={() => void record(selected, 'excused')}>Mark selected excused</button>
    </div>}
    {roster.participants.length ? <div className="coaching-table-frame" tabIndex={0} role="region" aria-label="Participant attendance roster">
      <table className="coaching-table attendance-table"><caption>Session participants</caption>
        <thead><tr><th scope="col">Participant</th><th scope="col">Attendance</th><th scope="col">Actions and history</th></tr></thead>
        <tbody>{roster.participants.map((row) => {
          const canMark = unfinalized && row.confirmed && row.attendance.status === 'unmarked';
          return <tr key={row.enrolment}><th scope="row">{row.name}{!row.confirmed && <p>Cancelled enrolment</p>}
            {bulk && canMark && <label className="attendance-select"><input type="checkbox" aria-label={'Select ' + row.name}
              checked={selected.includes(row.enrolment)} disabled={selected.length >= 50 && !selected.includes(row.enrolment)}
              onChange={(event) => select(event.target.checked ? [...selected, row.enrolment] : selected.filter((id) => id !== row.enrolment))} />Select</label>}
          </th><td><AttendanceBadge item={row.attendance} /></td>
            <td><div className="coaching-actions">
              {canMark && (classification === 'present' || classification === 'late') &&
                <button type="button" className="button button--ghost" disabled={mutation.busy}
                  aria-label={'Mark ' + row.name + ' ' + classification} onClick={() => void record([row.enrolment], classification)}>
                  Mark {classification}</button>}
              {bulk && canMark && (['absent', 'excused'] as const).map((status) => <button key={status}
                type="button" className="button button--ghost" disabled={mutation.busy}
                aria-label={'Mark ' + row.name + ' ' + status} onClick={() => void record([row.enrolment], status)}>Mark {status}</button>)}
              {(unfinalized || roster.session.status === 'completed') && row.confirmed && roster.permissions.includes('admin') && classification !== 'early' &&
                <AdminDialog title={'Correct attendance for ' + row.name} label={'Correct ' + row.name} csrf={csrf}
                  path={path + 'corrections/' + row.enrolment + '/'} method="PATCH"
                  payload={(data) => ({ status: data.get('status'), reason: data.get('reason'), revision: row.attendance.revision,
                    amendFinalized: Boolean(roster.finalization) })}
                  saved={() => changed('Attendance correction recorded.')}>
                  {roster.finalization && <p>This amends finalized attendance and can change achievement eligibility.</p>}
                  <label>New attendance status<select name="status" required defaultValue=""><option value="">Choose status</option>
                    {statuses.filter(([status]) => status !== row.attendance.status).map(([key, value]) =>
                      <option key={key} value={key}>{value}</option>)}</select></label>
                  <label>Correction reason<input name="reason" required maxLength={400} /></label>
                </AdminDialog>}
            </div><Audit row={row} /></td></tr>;
        })}</tbody>
      </table>
    </div> : <p>No participants match the selected attendance status.</p>}
  </section>;
}

function RosterPage({ reference, base, desk, csrf }: { reference: string; base: string; desk: boolean; csrf: string }) {
  const [params] = useSearchParams();
  const [filter, setFilter] = useState('');
  const [revision, reload] = useState(0);
  const [message, setMessage] = useState('');
  const path = staff + 'sessions/' + reference + '/';
  const request = useRequest(coachingPath(path, { status: filter, rev: String(revision) }), loadRoster);
  const roster = request.result.state === 'ready' ? request.result.value : request.previous;
  const changed = (message: string) => { setMessage(message); reload((value) => value + 1); };
  if (!roster) return request.result.state === 'error'
    ? <ScheduleError message={request.result.message} retry={request.retry} /> : <p role="status">Loading attendance roster…</p>;
  const review = roster.permissions.includes('mark') && !desk;
  const cancelled = roster.session.status === 'cancelled';
  const finalizable = roster.permissions.includes('admin') && !roster.finalization && (
    roster.session.status === 'completed' || cancelled && roster.summary.historicalRecorded > 0
  );
  return <>
    <CoachingHero label={desk ? 'Venue reception' : 'SportSync operations'} title={desk ? 'Session check-in' : 'Session attendance'} />
    <Link className="coaching-link" to={base + (params.size ? '?' + params : '')}>Back to attendance sessions</Link>
    <button type="button" className="button button--ghost" onClick={() => reload((value) => value + 1)}>Refresh roster</button>
    {message && <p className="attendance-confirmation" role="status">{message}</p>}
    {request.result.state === 'error' && <ScheduleError message={request.result.message} retry={request.retry} />}
    <div className="training-layout">
      <SessionCard session={roster.session} />
      {roster.permissions.includes('desk') && !roster.finalization && roster.session.status === 'scheduled' &&
        <CheckIn roster={roster} csrf={csrf} path={path} changed={changed} />}
    </div>
    <TimingNote timing={roster.timing} /><Summary values={roster.summary} />
    {roster.finalization ? <p className="coaching-badge">Attendance finalized</p>
      : cancelled && roster.summary.historicalRecorded > 0 ? <p role="status">Retained records await administrative review.</p>
        : review && <p className="coaching-notice">Session completion and attendance finalization are separate actions.</p>}
    {roster.finalization?.reason && <p>Finalization reason · {roster.finalization.reason}</p>}
    {finalizable && !desk && <AdminDialog title="Finalize attendance" label="Finalize attendance" csrf={csrf}
      path={path + 'finalize/'} method="POST" saved={() => changed('Attendance finalized.')}
      payload={(data) => ({ disposition: cancelled ? 'retain' : data.get('disposition') ?? '', reason: data.get('reason') ?? '' })}>
      {cancelled ? <p>Retain the recorded evidence for this cancelled session. Finalization closes the review.</p>
        : roster.summary.unmarked > 0 ? <>
          <p>{roster.summary.unmarked} unmarked {roster.summary.unmarked === 1 ? 'participant requires' : 'participants require'} an explicit disposition.</p>
          <label>Unmarked disposition<select name="disposition" required defaultValue="">
            <option value="">Choose a disposition</option><option value="absent">Mark absent</option><option value="excused">Mark excused</option>
          </select></label>
        </> : <p>Confirm the roster and lock its attendance records.</p>}
      {(cancelled || roster.summary.unmarked > 0) && <label>Disposition reason<input name="reason" required maxLength={400} /></label>}
    </AdminDialog>}
    {review && <><div className="schedule-controls">
      <label>Attendance status<select value={filter} onChange={(event) => setFilter(event.target.value)}>
        <option value="">All statuses</option>{Object.entries(attendanceLabels).map(([key, status]) => <option key={key} value={key}>{status}</option>)}
      </select></label>
    </div><ParticipantRoster roster={roster} path={path} csrf={csrf} changed={changed} /></>}
    {roster.permissions.includes('desk') && <section className="coaching-section"><h2>Recent check-ins</h2>
      {roster.recent.length ? <ul className="attendance-recent">{roster.recent.map((row) => <li key={row.enrolment}>
        <strong>{row.name}</strong><AttendanceBadge item={row.attendance} />
      </li>)}</ul> : <p>No check-ins recorded for this session.</p>}
    </section>}
  </>;
}

function PersonalHistory() {
  const { result, retry } = useRequest('', loadHistory);
  return <><CoachingHero label="My training" title="Attendance history" />
    <Link className="coaching-link" to="/account/training">Back to my training</Link>
    {result.state === 'loading' ? <p role="status">Loading your attendance…</p>
      : result.state === 'error' ? <ScheduleError message={result.message} retry={retry} /> : <>
        <dl className="attendance-counts">{([['attended', 'Sessions attended'], ['late', 'Late attendances'],
          ['absent', 'Confirmed absences'], ['excused', 'Excused absences']] as const).map(([key, label]) =>
          <div key={key}><dt>{label}</dt><dd>{result.value.summary[key]}</dd></div>)}</dl>
        {result.value.results.length ? <div className="schedule-cards">{result.value.results.map((row) =>
          <SessionCard key={row.enrolment} session={row.session}>
            <p className="coaching-meta">{row.session.sport.name}</p>
            {row.cancelled && <p>Cancelled enrolment</p>}
            {(!row.cancelled || row.attendance.status !== 'unmarked') && <AttendanceBadge item={row.attendance} />}
            <Link className="coaching-link" to={'/account/training/' + row.enrolment}>View enrolment</Link>
          </SessionCard>)}</div> : <p>No training attendance has been recorded.</p>}
      </>}
  </>;
}

export default function Attendance() {
  const { session, error, loading, refresh } = useIdentity();
  const { pathname } = useLocation();
  const { reference } = useParams();
  const user = session?.user;
  const personal = pathname === '/account/training/attendance';
  const coach = pathname.startsWith('/account/coaching/');
  const desk = pathname.startsWith('/staff/coaching/check-in');
  const base = coach ? '/account/coaching/attendance' : desk ? '/staff/coaching/check-in' : '/staff/coaching/attendance';
  if (!user && !loading && !error) return <Navigate replace to={'/login?next=' + encodeURIComponent(pathname)} />;
  if (user && !user.emailVerified) return <Navigate replace to="/verify-email" />;
  return <div className="wrap coaching-page">
    {loading ? <p role="status">Checking attendance access…</p>
      : error ? <ScheduleError message={error} retry={() => void refresh()} />
        : user && session && (personal ? isCustomer(user) : coach ? isCoach(user) : desk ? canUseDesk(user) : canManageCoaching(user))
          ? personal ? <PersonalHistory /> : reference
            ? <RosterPage key={reference} base={base} desk={desk} reference={reference} csrf={session.csrfToken} />
            : <Board base={base} desk={desk} />
          : <p role="alert">Your account does not have access to this attendance workspace.</p>}
  </div>;
}
