import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { CoachingHero } from '../coaching/Public';
import { ScheduleError } from '../coaching/Schedules';
import { useIdentity } from '../identity/Session';
import { displayTime, read, useWrite, wallTime, type EventRecord, type Options, type Page, type RegistrationRow } from './api';

type Workspace = Page<EventRecord> & { categories: Options; sports: { id: number; name: string }[];
  facilities: { id: number; name: string; venue: string; timeZone: string }[] };
type Detail = { event: EventRecord; admin: boolean; roster: RegistrationRow[]; next: number | null;
  audit: { recorded_at: string; kind: string; revision: number; reason: string; previous: string; current: string; actor: string }[] };
const workspace = (key: string, signal: AbortSignal) => read<Workspace>('staff/?' + key, signal);
const selected = (key: string, signal: AbortSignal) => key ? read<Detail>('staff/' + key, signal) : Promise.resolve(null);
const statuses = ['draft', 'scheduled', 'completed', 'cancelled', 'archived'];

function DraftForm({ options, record, csrf, saved }: { options: Workspace; record?: EventRecord;
  csrf: string; saved: (event: EventRecord) => void }) {
  const [facility, setFacility] = useState(record?.facility.id ?? 0);
  const [preview, setPreview] = useState('');
  const write = useWrite(csrf);
  const path = record ? 'staff/' + record.reference + '/' : 'staff/';
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const action = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value');
    const input = Object.fromEntries(new FormData(form));
    setPreview('');
    const data = await write.run<{ event?: EventRecord; available?: boolean; issue?: string }>(path, {
      ...input, featured: input.featured === 'on', preview: action === 'preview', ...(record && { revision: record.revision }),
    }, record ? 'PATCH' : 'POST');
    if (data?.event) saved(data.event);
    else if (data) setPreview(data.available ? 'Facility is available for this interval.' : data.issue ?? 'Facility is unavailable.');
  }
  return <form className="event-form" onSubmit={(event) => void submit(event)}>
    <label>Event title<input name="title" required maxLength={120} defaultValue={record?.title} /></label>
    <label>Category<select name="category" defaultValue={record?.category ?? ''} required><option value="">Choose category</option>
      {options.categories.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
    <label>Facility<select name="facility" required value={facility || ''} onChange={(event) => setFacility(Number(event.target.value))}>
      <option value="">Choose facility</option>{options.facilities.map((item) =>
        <option value={item.id} key={item.id}>{item.venue} · {item.name}</option>)}</select></label>
    <label>Sport<select name="sport" required defaultValue={record?.sportId ?? ''}><option value="">Choose sport</option>
      {options.sports.map((sport) => <option value={sport.id} key={sport.id}>{sport.name}</option>)}</select></label>
    <label>Organizer<input name="organizer" maxLength={120} required defaultValue={record?.organizer} /></label>
    <label>Participant capacity<input type="number" name="capacity" min={1} max={65535} required defaultValue={record?.capacity} /></label>
    <p className="event-span">All times are venue-local{options.facilities.find((item) => item.id === facility)?.timeZone
      ? ' · ' + options.facilities.find((item) => item.id === facility)?.timeZone : ''}.</p>
    {([['Event start', 'startsAt'], ['Event end', 'endsAt'], ['Registration opens', 'opensAt'],
      ['Registration closes', 'closesAt']] as const).map(([label, name]) =>
      <label key={name}>{label}<input type="datetime-local" name={name} required
        defaultValue={record ? wallTime(record[name], record.timeZone) : undefined} /></label>)}
    <label className="event-span">Description<textarea name="description" maxLength={1600} required defaultValue={record?.description} /></label>
    <label className="event-span">Eligibility information<input name="eligibility" maxLength={400} defaultValue={record?.eligibility} /></label>
    <label className="event-span"><span><input type="checkbox" name="featured" defaultChecked={record?.featured} /> Feature on event discovery</span></label>
    <div className="coaching-actions event-span">
      <button className="button button--ghost" type="submit" value="preview" disabled={write.busy}>Preview availability</button>
      <button className="button" type="submit" value="save" disabled={write.busy}>{record ? 'Save draft' : 'Create draft'}</button>
    </div>
    {preview && <p className="event-span" role="status">{preview}</p>}
    {write.error && <p className="event-span" role="alert">{write.error}</p>}
  </form>;
}

function Operations({ data, csrf, changed }: { data: Detail; csrf: string; changed: (message: string) => void }) {
  const { event } = data;
  const write = useWrite(csrf);
  const identity = useIdentity();
  const [action, setAction] = useState('');
  const [authError, setAuthError] = useState('');
  const [authPending, setAuthPending] = useState(false);
  const available: Options = event.status === 'draft' ? [['publish', 'Publish event']] : event.status === 'scheduled'
    ? [['capacity', 'Change capacity'], ['promote', 'Review waitlist for promotion'], ['cancel', 'Cancel event'], ['complete', 'Complete event']]
    : ['completed', 'cancelled'].includes(event.status) ? [['archive', 'Archive historical event']] : [];
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fields = new FormData(e.currentTarget);
    setAuthError('');
    if (action === 'cancel') {
      setAuthPending(true);
      try { await identity.post('reauthenticate/', { password: fields.get('password') }); }
      catch (error) { setAuthError(error instanceof Error ? error.message : 'Password confirmation failed.'); return; }
      finally { setAuthPending(false); }
    }
    const result = await write.run('staff/' + event.reference + '/lifecycle/', { action, revision: event.revision,
      ...(action === 'capacity' && { capacity: fields.get('capacity') }), ...(action === 'cancel' && { reason: fields.get('reason') }) });
    if (result) { changed('Event operation recorded.'); setAction(''); }
  }
  if (!available.length) return null;
  return <form className="event-form" onSubmit={(e) => void submit(e)}>
    <label>Event operation<select required value={action} onChange={(e) => setAction(e.target.value)}>
      <option value="">Choose operation</option>{available.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
    </select></label>
    {action === 'capacity' && <label>New capacity<input required name="capacity" type="number" min="1" defaultValue={event.capacity} /></label>}
    {action === 'cancel' && <><label>Cancellation reason<input required name="reason" maxLength={400} /></label>
      <label>Confirm your password<input required name="password" type="password" autoComplete="current-password" /></label></>}
    <div className="coaching-actions event-span"><button className="button" disabled={write.busy || authPending || !action}>Record event operation</button></div>
    {(authError || write.error) && <p role="alert">{authError || write.error}</p>}
  </form>;
}

function RosterRow({ registration, event, csrf, admin, changed }: { registration: RegistrationRow; event: EventRecord;
  csrf: string; admin: boolean; changed: (message: string) => void }) {
  const write = useWrite(csrf);
  const active = event.status === 'scheduled' && !registration.checkedInAt;
  const path = 'staff/' + event.reference + '/roster/' + registration.reference + '/';
  async function run(action: string, reason = '') {
    if (await write.run(path + action + '/', reason ? { reason } : {})) {
      changed(action === 'check-in' ? 'Participant checked in.' : 'Registration cancelled.');
    }
  }
  return <article className="coaching-card">
    <h3>{registration.customer}</h3><p>{registration.status}{registration.position ? ' · Queue ' + registration.position : ''}</p>
    {registration.checkedInAt && <p>Checked in · {displayTime(registration.checkedInAt, event.timeZone)}</p>}
    {active && registration.status === 'confirmed' && <div className="coaching-actions">
      <button className="button button--ghost" disabled={write.busy} onClick={() => void run('check-in')}>Confirm check-in</button>
    </div>}
    {admin && active && ['confirmed', 'waitlisted', 'waitlist closed'].includes(registration.status) &&
      <details><summary>Cancel participant registration</summary><form className="event-form" onSubmit={(e) => {
        e.preventDefault(); void run('cancel', String(new FormData(e.currentTarget).get('reason')));
      }}><label>Reason<input name="reason" maxLength={400} required /></label>
        <button className="button button--ghost" disabled={write.busy}>Cancel registration</button></form></details>}
    {write.error && <p role="alert">{write.error}</p>}
  </article>;
}

function EventWorkspace({ data, options, csrf, changed, saved, email, lookup, page }: {
  data: Detail; options: Workspace; csrf: string; changed: (message: string) => void; saved: (row: EventRecord) => void;
  email: string; lookup: (address: string) => void; page: (offset: number) => void;
}) {
  const { event } = data;
  return <div className="event-ops">
    <section className="coaching-card">
      <h2>{event.title}</h2>
      <p>{event.venue.name} · {event.status} · capacity {event.capacity}</p>
      <p>{displayTime(event.startsAt, event.timeZone)} to {displayTime(event.endsAt, event.timeZone)}</p>
      {event.status !== 'draft' && event.status !== 'archived' && <Link to={'/events/' + event.reference}>Public event detail</Link>}
      {data.admin && event.status === 'draft' && <details><summary>Edit event draft</summary>
        <DraftForm key={event.revision} options={options} record={event} csrf={csrf} saved={saved} /></details>}
      {data.admin && <Operations data={data} csrf={csrf} changed={changed} />}
    </section>
    <section className="coaching-card">
      <h2>Participant roster</h2>
      <form className="coaching-filters" onSubmit={(e) => {
        e.preventDefault(); lookup(String(new FormData(e.currentTarget).get('email') ?? ''));
      }}>
        <label>Participant email<input name="email" type="email" defaultValue={email} /></label>
        <button className="button button--ghost">Find participant</button>
      </form>
      {data.roster.length ? <div className="event-grid">{data.roster.map((row) =>
        <RosterRow key={row.reference} registration={row} event={event} csrf={csrf} admin={data.admin} changed={changed} />)}</div>
        : <p>No matching participants.</p>}
      {data.next && <button className="button button--ghost" onClick={() => page(data.next!)}>More participants</button>}
    </section>
    {data.admin && <section className="coaching-card">
      <h2>Event audit</h2>
      {data.audit.length ? <ul>{data.audit.map((item, index) => <li key={index}>
        {displayTime(item.recorded_at, event.timeZone)} · {item.actor} · {item.kind} · revision {item.revision}
        {item.current && ' · ' + item.current}{item.reason && ' · ' + item.reason}
      </li>)}</ul> : <p>No event operations recorded.</p>}
    </section>}
  </div>;
}

export default function StaffEvents({ csrf }: { csrf: string }) {
  const [revision, setRevision] = useState(0);
  const [active, setActive] = useState('');
  const [filters, setFilters] = useState('');
  const [offset, setOffset] = useState(0);
  const [rosterOffset, setRosterOffset] = useState(0);
  const [email, setEmail] = useState('');
  const [notice, setNotice] = useState('');
  const params = new URLSearchParams(filters);
  params.set('revision', String(revision));
  if (offset) params.set('offset', String(offset));
  const index = useRequest(params.toString(), workspace);
  const view = useRequest(active ? active + '/?' + new URLSearchParams({
    revision: String(revision), email, offset: rosterOffset ? String(rosterOffset) : '',
  }) : '', selected);
  const options = index.result.state === 'ready' ? index.result.value : index.previous;
  function changed(message: string) {
    setNotice(message);
    setRevision((value) => value + 1);
  }
  function saved(record: EventRecord) {
    setActive(record.reference);
    setEmail('');
    setRosterOffset(0);
    changed('Event draft saved.');
  }
  return <>
    <CoachingHero label="Venue operations" title="Event workspace" />
    {notice && <p role="status">{notice}</p>}
    {options && options.facilities.length > 0 && <details className="coaching-card"><summary>New event draft</summary>
      <DraftForm options={options} csrf={csrf} saved={saved} /></details>}
    <section className="coaching-card">
      <h2>Venue event schedule</h2>
      <form className="coaching-filters" onSubmit={(e) => {
        e.preventDefault(); setOffset(0); setFilters(new URLSearchParams(Object.entries(Object.fromEntries(new FormData(e.currentTarget))).map(
          ([key, value]) => [key, String(value)],
        )).toString());
      }}>
        <label>Search venue events<input name="q" type="search" /></label>
        <label>Status<select name="status"><option value="">All statuses</option>
          {statuses.map((status) => <option key={status}>{status}</option>)}</select></label>
        <button className="button button--ghost">Filter schedule</button>
      </form>
      {index.result.state === 'error' ? <ScheduleError message={index.result.message} retry={index.retry} />
        : index.result.state === 'loading' ? <p role="status">Loading event schedule…</p>
          : index.result.value.results.length ? <ul>{index.result.value.results.map((record) => <li key={record.reference}>
            <button className="button button--ghost" type="button" onClick={() => {
              setEmail(''); setRosterOffset(0); setActive(record.reference);
            }}>{record.title}</button> {displayTime(record.startsAt, record.timeZone)} · {record.venue.name} · {record.status}
          </li>)}</ul> : <p>No events match this schedule.</p>}
      {offset > 0 && <button className="button button--ghost" onClick={() => setOffset(0)}>Latest events</button>}
      {index.result.state === 'ready' && index.result.value.next &&
        <button className="button button--ghost" onClick={() => setOffset(offset + 30)}>Older events</button>}
    </section>
    {view.result.state === 'error' ? <ScheduleError message={view.result.message} retry={view.retry} />
      : view.result.state === 'loading' && active ? <p role="status">Loading selected event…</p>
        : view.result.state === 'ready' && view.result.value && options &&
          <EventWorkspace key={active} data={view.result.value} options={options} csrf={csrf} changed={changed} saved={saved}
            email={email} lookup={(address) => { setEmail(address); setRosterOffset(0); }} page={setRosterOffset} />}
  </>;
}
