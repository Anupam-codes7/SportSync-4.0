import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { IdentityError } from '../identity/api';
import { coachingPath, readCoaching, saveCoaching, type StaffOption, type StaffOptions, type Status } from './api';
import { dayLabel, intervalLabel, ScheduleError, SessionCard, sessionStatuses, shiftDay, type StaffSession } from './Schedules';

type Venue = StaffOption & { timeZone: string; today: string };
type Batch = { id: number; reference: string; name: string; programme: { reference: string; name: string }; venue: StaffOption; timeZone: string };
type ScheduleOptions = {
  venues: Venue[]; sports: StaffOption[]; batches: Batch[];
  programmes: { id: number; reference: string; name: string; venue: number; sport: number; status: Status;
    coaches: { id: number; displayName: string }[]; facilities: number[] }[];
};
type Preview = { timeZone: string; occurrences: { date: string; message: string; localStartsAt: string; localEndsAt: string }[] };
type Mutation = <T>(path: string, method: 'POST' | 'PATCH', body: object) => Promise<T | undefined>;
const loadOptions = (_: string, signal: AbortSignal) => readCoaching<ScheduleOptions>('staff/schedule/options/', signal);
const loadFacilityOptions = (_: string, signal: AbortSignal) => readCoaching<StaffOptions>('staff/options/', signal);
const loadCalendar = (key: string, signal: AbortSignal) => readCoaching<{ results: StaffSession[] }>(key, signal);
const loadDetail = (key: string, signal: AbortSignal) => key
  ? readCoaching<{ session: StaffSession; hasAttendance: boolean; changes: { revision: number; recorded_at: string; snapshot: { status: StaffSession['status']; startsAt: string; endsAt: string; timeZone: string } }[] }>(key, signal)
  : Promise.resolve(null);

function useMutation(csrf: string) {
  const pending = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<IdentityError>();
  async function mutate<T>(path: string, method: 'POST' | 'PATCH', body: object) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError(undefined);
    try {
      return await saveCoaching<T>('staff/schedule/' + path, csrf, method, body);
    } catch (failure) {
      setError(failure instanceof IdentityError ? failure : new IdentityError('Scheduling services are unavailable.'));
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }
  return { busy, error, mutate };
}

function MutationError({ error }: { error?: IdentityError }) {
  if (!error) return null;
  return <div className="coaching-form-feedback" role="alert"><p>{error.message}</p>
    <ul>{Object.entries(error.fields).flatMap(([field, values]) => values.map((value) => <li key={field + value}>{value}</li>))}</ul></div>;
}

function BatchEditor({ options, csrf, changed }: { options: ScheduleOptions; csrf: string; changed: (message: string) => void }) {
  const { busy, error, mutate } = useMutation(csrf);
  const [selected, choose] = useState('');
  const batch = options.batches.find((item) => item.reference === selected);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const body = batch ? { name: data.get('name') } : { name: data.get('name'), programme: Number(data.get('programme')) };
    void mutate<{ batch: Batch }>(batch ? 'batches/' + batch.reference + '/' : 'batches/', batch ? 'PATCH' : 'POST', body)
      .then((result) => {
        if (!result) return;
        choose(result.batch.reference);
        changed(batch ? 'Batch renamed.' : 'Training batch created.');
      });
  }
  return <details className="schedule-workspace-section"><summary>Manage training batches</summary>
    <form className="coaching-editor" onSubmit={submit}>
      <h2>{batch ? 'Rename batch' : 'Create training batch'}</h2>
      <MutationError error={error} />
      <label>Training batch<select value={selected} onChange={(event) => choose(event.target.value)}>
        <option value="">Create a batch</option>
        {options.batches.map((item) => <option key={item.reference} value={item.reference}>{item.name} · {item.venue.name}</option>)}
      </select></label>
      {!batch ? <label>Training programme<select name="programme" required defaultValue="">
        <option value="">Choose a programme</option>
        {options.programmes.map((item) => <option key={item.id} value={item.id}>{item.name} · {options.venues.find((venue) => venue.id === item.venue)?.name}</option>)}
      </select></label> : <p>{batch.programme.name} · {batch.venue.name}</p>}
      <label>Batch name<input key={batch?.reference + (batch?.name ?? '')} name="name" required maxLength={120} defaultValue={batch?.name ?? ''} /></label>
      <div><button className="button" disabled={busy}>{batch ? 'Save batch name' : 'Create batch'}</button></div>
    </form>
  </details>;
}

function SessionEditor({ session, options, facilities, day, mutate, busy, saved }: {
  session?: StaffSession; options: ScheduleOptions; facilities: StaffOptions['facilities']; day: string;
  mutate: Mutation; busy: boolean; saved: (message: string) => void;
}) {
  const [batchId, chooseBatch] = useState(session?.batch.id ?? 0);
  const [dateInput, setDateInput] = useState(session?.date ?? day);
  const [dates, setDates] = useState<string[]>([]);
  const [preview, setPreview] = useState<{ preview: Preview; values: object }>();
  const [confirm, setConfirm] = useState(false);
  const batch = options.batches.find((item) => item.id === batchId);
  const programme = options.programmes.find((item) => item.reference === batch?.programme.reference);
  const eligibleFacilities = facilities.filter((item) => item.venue === programme?.venue && item.sports.includes(programme.sport)
    && (!programme.facilities.length || programme.facilities.includes(item.id)));
  const endpoint = session ? 'sessions/' + session.reference + '/' : 'sessions/';
  const method = session ? 'PATCH' : 'POST';
  const conflicted = preview?.preview.occurrences.some((item) => item.message);
  function invalidate() { setPreview(undefined); setConfirm(false); }
  function check(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    invalidate();
    const data = new FormData(event.currentTarget);
    const values = {
      ...(session ? { revision: session.revision } : { batch: batchId }),
      dates: !session && dates.length ? dates : [dateInput], startTime: data.get('startTime'), endTime: data.get('endTime'),
      endNextDay: data.has('endNextDay'), facility: Number(data.get('facility')), coaches: data.getAll('coaches').map(Number),
    };
    void mutate<Preview>(endpoint, method, { ...values, action: 'preview' }).then((value) => {
      if (value) setPreview({ preview: value, values });
    });
  }
  function store(action: 'draft' | 'publish' | 'edit') {
    if (!preview || !confirm || conflicted) return;
    void mutate(endpoint, method, { ...preview.values, action }).then((response) => {
      if (!response) return;
      invalidate();
      saved(action === 'publish' ? 'Sessions scheduled.' : action === 'draft' ? 'Draft sessions created.' : 'Session updated.');
    });
  }
  if (session && !programme) return <p>The programme is unavailable for changes to session assignments.</p>;
  return <form className="coaching-editor" onSubmit={check} onChange={invalidate}>
    <h2>{session ? 'Edit session' : 'New training sessions'}</h2>
    {!session ? <label>Session batch<select required disabled={busy} value={batchId || ''} onChange={(event) => chooseBatch(Number(event.target.value))}>
      <option value="">Choose a batch</option>
      {options.batches.filter((item) => options.programmes.some((programme) => programme.reference === item.programme.reference))
        .map((item) => <option key={item.id} value={item.id}>{item.name} · {item.venue.name}</option>)}
    </select></label> : <p>{session.batch.name} · {session.venue.name}</p>}
    {batch && <p className="coaching-meta">Venue time · {batch.timeZone}</p>}
    <fieldset disabled={busy}>
      <legend>Session times and assignments</legend>
      <div className="coaching-form-grid">
        <label>Occurrence date<input type="date" value={dateInput} onChange={(event) => setDateInput(event.target.value)} required={dates.length === 0} /></label>
        <label>Start time<input name="startTime" type="time" required defaultValue={session?.localStartsAt.slice(11, 16)} /></label>
        <label>End time<input name="endTime" type="time" required defaultValue={session?.localEndsAt.slice(11, 16)} /></label>
        <label>Facility<select key={batchId} name="facility" defaultValue={session?.facility.id ?? ''} required>
          <option value="">Choose a facility</option>{eligibleFacilities.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>
      </div>
      <div className="coaching-choices"><label><input name="endNextDay" type="checkbox" defaultChecked={Boolean(session && session.localEndsAt.slice(0, 10) !== session.date)} />Ends the following day</label></div>
      {!session && <>
        <button type="button" className="button button--ghost" disabled={!dateInput || dates.length >= 24 || dates.includes(dateInput)}
          onClick={() => { setDates((items) => [...items, dateInput].sort()); invalidate(); }}>Add occurrence date</button>
        {dates.length > 0 && <ul className="schedule-date-list" aria-label="Selected dates">{dates.map((date) => <li key={date}>
          <button type="button" className="button button--ghost" aria-label={'Remove ' + dayLabel(date)}
            onClick={() => { setDates((items) => items.filter((item) => item !== date)); invalidate(); }}>{dayLabel(date)} ×</button>
        </li>)}</ul>}
      </>}
    </fieldset>
    <fieldset disabled={busy}><legend>Assigned coaches</legend>
      {programme?.coaches.length ? <div className="coaching-choices" key={batchId}>{programme.coaches.map((coach) => <label key={coach.id}>
        <input type="checkbox" name="coaches" value={coach.id} defaultChecked={session?.coaches.some((item) => item.id === coach.id)} />
        {coach.displayName}</label>)}</div> : <p>No eligible coaches are assigned to this programme.</p>}
    </fieldset>
    <div><button className="button button--ghost" disabled={busy || !programme}>Preview and check availability</button></div>
    {preview && <section className="schedule-preview" aria-label="Occurrence preview">
      <h3>Occurrence preview</h3><p className="coaching-meta">{preview.preview.timeZone}</p>
      <ul>{preview.preview.occurrences.map((item) => <li key={item.date}>
        <strong>{dayLabel(item.date)} · {intervalLabel(item.localStartsAt, item.localEndsAt)}</strong> · {item.message || 'Available at preview'}
      </li>)}</ul>
      {conflicted ? <p role="alert">Resolve the conflicts before saving any occurrence.</p> : <>
        <div className="coaching-choices"><label><input type="checkbox" checked={confirm}
          onChange={(event) => { event.stopPropagation(); setConfirm(event.target.checked); }} />Confirm these occurrences</label></div>
        <div className="schedule-actions">
          {session ? <button type="button" className="button" disabled={!confirm || busy} onClick={() => store('edit')}>Save session changes</button>
            : <>
              <button type="button" className="button button--ghost" disabled={!confirm || busy} onClick={() => store('draft')}>Save drafts</button>
              <button type="button" className="button" disabled={!confirm || busy || programme?.status !== 'published'} onClick={() => store('publish')}>Publish sessions</button>
            </>}
        </div>
        {!session && programme?.status !== 'published' && <p className="coaching-notice">Publish the programme before scheduling these sessions publicly.</p>}
      </>}
    </section>}
  </form>;
}

function Calendar({ sessions, day, days, list, select }: {
  sessions: StaffSession[]; day: string; days: number; list: boolean; select: (reference: string) => void;
}) {
  if (!sessions.length) return <p className="coaching-message" role="status">No sessions in this calendar range.</p>;
  const render = (session: StaffSession) => <SessionCard key={session.reference} session={session} select={() => select(session.reference)} />;
  return list ? <div className="schedule-cards">{sessions.map(render)}</div> : <div className="schedule-week">
    {Array.from({ length: days }, (_, index) => shiftDay(day, index)).map((date) => {
      const entries = sessions.filter((session) => session.date === date);
      return <section key={date} className="schedule-day"><h3>{dayLabel(date)}</h3>{entries.length ? entries.map(render) : <p>No sessions</p>}</section>;
    })}
  </div>;
}

function ScheduleBoard({ csrf, options, inventory, revision, changed }: {
  csrf: string; options: ScheduleOptions; inventory: StaffOptions; revision: number; changed: (message: string) => void;
}) {
  const [venue, setVenue] = useState('');
  const [sport, setSport] = useState('');
  const [status, setStatus] = useState('');
  const [enteredDay, setDay] = useState('');
  const [days, setDays] = useState(7);
  const [list, setList] = useState(false);
  const [selected, select] = useState('');
  const [mode, setMode] = useState<'view' | 'new' | 'edit'>('view');
  const heading = useRef<HTMLHeadingElement>(null);
  const venueOption = options.venues.find((item) => item.slug === venue) ?? options.venues[0];
  const day = enteredDay || venueOption?.today || '';
  const calendar = useRequest(coachingPath('staff/schedule/calendar/', { date: day, days: String(days), venue, sport, status, rev: String(revision) }), loadCalendar);
  const detail = useRequest(selected && 'staff/schedule/sessions/' + selected + '/?rev=' + revision, loadDetail);
  const { busy, error, mutate } = useMutation(csrf);
  const session = detail.result.state === 'ready' ? detail.result.value?.session : undefined;
  useEffect(() => { if (selected || mode !== 'view') heading.current?.focus(); }, [selected, mode]);
  function action(kind: 'publish' | 'cancel' | 'complete', reason?: string, attendanceDisposition?: string) {
    if (!session) return;
    void mutate('sessions/' + session.reference + '/', 'PATCH', { action: kind, reason, attendanceDisposition, revision: session.revision })
      .then((result) => { if (result) changed(kind === 'publish' ? 'Session published.' : kind === 'cancel' ? 'Session cancelled.' : 'Completion recorded.'); });
  }
  return <>
    <BatchEditor options={options} csrf={csrf} changed={changed} />
    <div className="schedule-editor-heading"><h2>Operational calendar</h2><button type="button" className="button"
      disabled={!options.programmes.length || !options.batches.length}
      onClick={() => { select(''); setMode('new'); }}>New sessions</button></div>
    {!day ? <p>Create a programme and a training batch to start planning sessions.</p> : <>
      <div className="schedule-controls" aria-label="Calendar filters">
        <label>Calendar date<input type="date" value={day} onChange={(event) => setDay(event.target.value)} /></label>
        <label>Venue<select value={venue} onChange={(event) => { setVenue(event.target.value); setDay(''); }}>
          <option value="">All venues</option>{options.venues.map((item) => <option key={item.id} value={item.slug}>{item.name}</option>)}</select></label>
        <label>Sport<select value={sport} onChange={(event) => setSport(event.target.value)}>
          <option value="">All sports</option>{options.sports.map((item) => <option key={item.id} value={item.slug}>{item.name}</option>)}</select></label>
        <label>Session status<select value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">All statuses</option>{Object.entries(sessionStatuses).map(([key, title]) => <option key={key} value={key}>{title}</option>)}</select></label>
        <label>Range<select value={days} onChange={(event) => setDays(Number(event.target.value))}><option value={7}>Week</option><option value={1}>Day</option></select></label>
      </div>
      <div className="schedule-actions">
        <button type="button" className="button button--ghost" onClick={() => setDay(shiftDay(day, -days))}>Previous {days === 7 ? 'week' : 'day'}</button>
        <button type="button" className="button button--ghost" onClick={() => setDay('')}>Today</button>
        <button type="button" className="button button--ghost" onClick={() => setDay(shiftDay(day, days))}>Next {days === 7 ? 'week' : 'day'}</button>
        <button type="button" className="button button--ghost" aria-pressed={list} onClick={() => setList((value) => !value)}>List view</button>
      </div>
      <p className="coaching-meta">{dayLabel(day)}{days === 7 && ' – ' + dayLabel(shiftDay(day, 6))} · Venue-local dates</p>
      {calendar.result.state === 'loading' && <p role="status">Loading calendar…</p>}
      {calendar.result.state === 'error' && <ScheduleError message={calendar.result.message} retry={calendar.retry} />}
      {calendar.result.state === 'ready' && <Calendar sessions={calendar.result.value.results} day={day} days={days} list={list}
        select={(reference) => { select(reference); setMode('view'); }} />}
    </>}
    {(selected || mode !== 'view') && <section className="schedule-workspace-section">
      <div className="schedule-editor-heading"><h2 tabIndex={-1} ref={heading}>{session ? 'Session record' : 'Plan a session'}</h2>
        <button className="button button--ghost" type="button" onClick={() => { select(''); setMode('view'); }}>Close editor</button></div>
      <MutationError error={error} />
      {selected && detail.result.state === 'loading' && <p role="status">Loading session…</p>}
      {selected && detail.result.state === 'error' && <ScheduleError message={detail.result.message} retry={detail.retry} />}
      {session && <><SessionCard session={session} />
        <Link className="coaching-link" to={'/staff/coaching/enrolments/' + session.reference}>Manage enrolment and capacity</Link>
        {session.status !== 'draft' && <Link className="coaching-link" to={'/staff/coaching/attendance/' + session.reference}>Review attendance</Link>}
        {session.cancellationReason && <p>Cancellation reason · {session.cancellationReason}</p>}
        {mode === 'view' && <div className="schedule-actions">
          {(session.status === 'draft' || (session.status === 'scheduled' && session.timing === 'upcoming')) &&
            <button type="button" className="button button--ghost" onClick={() => setMode('edit')}>Edit session</button>}
          {session.status === 'draft' && session.timing === 'upcoming' &&
            <button type="button" disabled={busy} className="button" onClick={() => action('publish')}>Publish draft</button>}
          {session.status === 'scheduled' && session.timing === 'elapsed' &&
            <button type="button" disabled={busy} className="button" onClick={() => action('complete')}>Confirm completion</button>}
        </div>}
        {mode === 'view' && (session.status === 'draft' || session.status === 'scheduled') &&
          <details><summary>Cancel session</summary><form className="coaching-editor" onSubmit={(event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            action('cancel', String(data.get('reason')), data.has('retainAttendance') ? 'retain_for_review' : undefined);
          }}><label>Cancellation reason<input name="reason" required maxLength={400} /></label>
            <div className="coaching-choices">
              <label><input type="checkbox" name="retainAttendance"
                required={detail.result.state === 'ready' && detail.result.value?.hasAttendance === true} />
                Retain any recorded attendance for administrative review</label>
            </div>
            <div><button className="button" disabled={busy}>Confirm cancellation</button></div></form></details>}
        {detail.result.state === 'ready' && detail.result.value && <details><summary>Change history</summary>
          <ul>{detail.result.value.changes.map((event) => <li key={event.revision}>
            Revision {event.revision} · {sessionStatuses[event.snapshot.status]} · <time dateTime={event.recorded_at}>{event.recorded_at.slice(0, 16).replace('T', ' ')} UTC</time>
          </li>)}</ul></details>}
      </>}
      {(mode === 'new' || (mode === 'edit' && session)) &&
        <SessionEditor key={session?.reference ?? 'new'} session={session} options={options} facilities={inventory.facilities}
          day={day} mutate={mutate} busy={busy} saved={(message) => { changed(message); setMode('view'); }} />}
    </section>}
  </>;
}

export default function ScheduleWorkspace({ csrf }: { csrf: string }) {
  const [revision, reload] = useState(0);
  const [message, notify] = useState('');
  const schedule = useRequest(String(revision), loadOptions);
  const inventory = useRequest('', loadFacilityOptions);
  const options = schedule.result.state === 'ready' ? schedule.result.value : schedule.previous;
  const changed = (message: string) => { notify(message); reload((value) => value + 1); };
  return <>
    {message && <p className="coaching-form-feedback" role="status">{message}</p>}
    {[schedule, inventory].map((request, index) => request.result.state === 'error'
      ? <ScheduleError key={index} message={request.result.message} retry={request.retry} /> : null)}
    {options && inventory.result.state === 'ready'
      ? <ScheduleBoard csrf={csrf} options={options} inventory={inventory.result.value} revision={revision} changed={changed} />
      : <p role="status">Loading scheduling options…</p>}
  </>;
}
