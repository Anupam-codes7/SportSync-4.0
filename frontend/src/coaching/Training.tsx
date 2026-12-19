import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link, Navigate, useLocation, useParams } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { useIdentity } from '../identity/Session';
import { isCustomer } from '../reservations/api';
import { canManageCoaching, coachingPath, isCoach, readCoaching } from './api';
import {
  enrolmentStatuses, useEnrolmentMutation, type Availability, type CustomerEligibility, type JoinAction,
  type PublicTraining, type Roster, type RosterTicket, type Ticket, type TicketDetails, type Written,
} from './enrolmentApi';
import { CoachingHero } from './Public';
import { availabilityLabel, ScheduleError, SessionCard, type Session } from './Schedules';
import './training.css';
import { attendanceLabels } from './attendanceApi';

const loadPublic = (key: string, signal: AbortSignal) => readCoaching<PublicTraining>('sessions/' + key + '/', signal);
const loadCustomer = (key: string, signal: AbortSignal) => key ? readCoaching<CustomerEligibility>(key, signal) : Promise.resolve(null);
const loadDirectory = (key: string, signal: AbortSignal) =>
  readCoaching<{ upcoming: TicketDetails[]; history: TicketDetails[] }>('training/enrolments/' + key, signal);
const loadTicket = (key: string, signal: AbortSignal) => readCoaching<{ enrolment: Ticket; session: Session }>(key, signal);
const loadRoster = (key: string, signal: AbortSignal) => readCoaching<Roster>(key, signal);
const loadCoach = (reference: string, signal: AbortSignal) =>
  readCoaching<{ session: Session; confirmedCount: number; participants: { name: string }[] }>('me/sessions/' + reference + '/roster/', signal);
const detailPath = (ref: string) => '/account/training/' + ref;
const programmePath = (session: Session) => '/programmes/' + session.programme.reference;

function TicketStatus({ ticket }: { ticket: Ticket }) {
  return <div className="training-status">
    <p className="coaching-badge">{enrolmentStatuses[ticket.status]}</p>
    {ticket.waitlistPosition !== null && <p>Waitlist position {ticket.waitlistPosition}</p>}
    {ticket.status === 'confirmed' && ticket.promotedAt && <p>Promoted from the waitlist</p>}
    {ticket.dispositionReason && <p>{ticket.dispositionReason}</p>}
    {ticket.isSynthetic && <p className="coaching-notice">Demo enrolment</p>}
  </div>;
}

function Confirm({ label, title, children, busy, error, reset, execute, reason, dismissOnError }: {
  label: string; title: string; children: ReactNode; busy: boolean; error?: string; reset: () => void;
  execute: (reason: string) => Promise<boolean>; reason?: 'required' | 'optional'; dismissOnError?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (error && dismissOnError) dialog.current?.close();
  }, [error, dismissOnError]);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const note = String(new FormData(form).get('reason') ?? '');
    void execute(note).then((success) => { if (success) { dialog.current?.close(); form.reset(); } });
  }
  return <>
    <button type="button" className="button button--ghost" disabled={busy}
      onClick={() => { reset(); dialog.current?.showModal(); }}>{label}</button>
    <dialog ref={dialog} className="training-dialog" aria-label={title}
      onCancel={(event) => { if (busy) event.preventDefault(); }}>
      <form onSubmit={submit}>
        <h2>{title}</h2><div className="training-dialog-copy">{children}</div>
        {reason && <label>{reason === 'optional' ? 'Reason (optional)' : 'Cancellation reason'}
          <input name="reason" maxLength={400} required={reason === 'required'} /></label>}
        {error && !dismissOnError && <p role="alert">{error}</p>}
        <div className="coaching-actions">
          <button type="button" className="button button--ghost" autoFocus disabled={busy} onClick={() => dialog.current?.close()}>Back</button>
          <button className="button" disabled={busy}>{busy ? 'Saving…' : 'Confirm'}</button>
        </div>
      </form>
    </dialog>
  </>;
}

function SessionLinks({ session }: { session: Session }) {
  return <div className="coaching-actions">
    <Link className="coaching-link" to={programmePath(session)}>Programme</Link>
    {session.coaches.map((coach) => <Link key={coach.reference} className="coaching-link" to={'/coaches/' + coach.reference}>{coach.displayName}</Link>)}
  </div>;
}

function EnrolControl({ availability, busy, error, clear, execute, dismissOnError }: {
  availability: Availability; busy: boolean; error?: string; clear: () => void;
  execute: (action: JoinAction) => Promise<boolean>; dismissOnError?: boolean;
}) {
  if (!availability.open) return null;
  const action = availability.availableSeats ? 'enrol' : 'waitlist';
  const label = action === 'enrol' ? 'Enrol now' : 'Join waitlist';
  return <Confirm key={action} label={label} title={action === 'enrol' ? 'Confirm training enrolment' : 'Confirm waitlist entry'}
    busy={busy} error={error} reset={clear} execute={() => execute(action)} dismissOnError={dismissOnError}>
    {action === 'enrol' ? <p>Reserve one seat for this session. Changes in availability and your schedule are checked when you confirm.</p>
      : <p>Join the queue for this session. If a seat opens before it starts, eligible customers are promoted in order.</p>}
  </Confirm>;
}

function PublicSession({ reference }: { reference: string }) {
  const identity = useIdentity();
  const [revision, reload] = useState(0);
  const [confirmation, setConfirmation] = useState('');
  const [written, setWritten] = useState<Written>();
  const publicData = useRequest(reference, loadPublic);
  const user = identity.session?.user;
  const customer = Boolean(user && user.emailVerified && isCustomer(user));
  const key = 'training/sessions/' + reference + '/';
  const personal = useRequest(customer ? key + '?rev=' + revision : '', loadCustomer);
  const mutation = useEnrolmentMutation(identity.session?.csrfToken ?? '');
  if (publicData.result.state === 'loading') return <p role="status">Loading training session…</p>;
  if (publicData.result.state === 'error') return <ScheduleError message={publicData.result.message} retry={publicData.retry} />;
  const { session } = publicData.result.value;
  const customerData = personal.result.state === 'ready' ? personal.result.value : personal.previous;
  const availability = customerData?.availability ?? written?.availability ?? publicData.result.value.availability;
  const active = customerData?.enrolment ?? written?.enrolment;
  const availabilityChanged = ['session_full', 'seat_available', 'session_unavailable'].includes(mutation.error?.code ?? '');
  async function join(action: JoinAction) {
    const result = await mutation.run<Written>(key, 'POST', { action });
    if (!result) {
      reload((value) => value + 1);
      return false;
    }
    setWritten(result);
    setConfirmation(result.enrolment.status === 'confirmed' ? 'Your enrolment is confirmed.' : 'Your waitlist place is saved.');
    reload((value) => value + 1);
    return true;
  }
  return <>
    <CoachingHero label="SportSync training" title={session.programme.name} />
    <SessionLinks session={session} />
    <div className="training-layout">
      <SessionCard session={session} />
      <section className="training-panel"><h2>Session availability</h2>
        <p className="coaching-badge">{availabilityLabel(availability)}</p>
        {availability.queueHasPriority && Boolean(availability.availableSeats) && <p>Existing waitlist entries have priority.</p>}
        {confirmation && <p role="status">{confirmation}</p>}
        {active ? <><TicketStatus ticket={active} /><Link className="coaching-link" to={detailPath(active.reference)}>View enrolment details</Link></>
          : customer ? <>
            {personal.result.state === 'loading' && !customerData && <p role="status">Checking eligibility…</p>}
            {personal.result.state === 'error' && <ScheduleError message={personal.result.message} retry={personal.retry} />}
            {customerData && (!customerData.eligibility.allowed ? <p role="status">{customerData.eligibility.message}</p>
              : <EnrolControl availability={availability} busy={mutation.busy} error={mutation.error?.message} clear={mutation.clear}
                execute={join} dismissOnError={availabilityChanged} />)}
          </> : identity.loading ? <p role="status">Checking account…</p>
            : identity.error ? <p role="alert">{identity.error}</p>
              : !user && availability.open ? <Link className="button" to={'/login?next=' + encodeURIComponent('/training/sessions/' + reference)}>Sign in to enrol</Link>
                : user && !user.emailVerified ? <Link className="coaching-link" to="/verify-email">Verify your email</Link>
                  : user && availability.open && <p>Enrolment requires a verified customer account.</p>}
        {availabilityChanged && <p role="alert">{mutation.error?.message}</p>}
      </section>
    </div>
  </>;
}

function TrainingDashboard() {
  const { result, retry } = useRequest('', loadDirectory);
  return <><CoachingHero label="Athlete account" title="My training" action={<Link className="button button--ghost" to="/programmes">Browse programmes</Link>} />
    <Link className="coaching-link" to="/account">Account</Link>
    <Link className="coaching-link" to="/account/training/attendance">Attendance history</Link>
    <Link className="coaching-link" to="/account/progress">Training progress</Link>
    {result.state === 'loading' ? <p role="status">Loading your training…</p>
      : result.state === 'error' ? <ScheduleError message={result.message} retry={retry} />
        : ([
          ['Upcoming confirmed', result.value.upcoming.filter((item) => item.status === 'confirmed')],
          ['Waitlist', result.value.upcoming.filter((item) => item.status === 'waitlisted')],
          ['Enrolment history', result.value.history],
        ] as const).map(([title, items]) => <section className="coaching-section" key={title}>
          <h2>{title}</h2>{items.length ? <div className="schedule-cards">{items.map((item) =>
            <SessionCard key={item.reference} session={item.session}>
              <TicketStatus ticket={item} /><SessionLinks session={item.session} />
              <Link className="coaching-link" to={detailPath(item.reference)}>View enrolment details</Link>
            </SessionCard>)}</div> : <p>No records in this section.</p>}
        </section>)}
  </>;
}

function EnrolmentDetail({ reference, csrf }: { reference: string; csrf: string }) {
  const path = 'training/enrolments/' + reference + '/';
  const { result, retry } = useRequest(path, loadTicket);
  const [updated, setUpdated] = useState<Ticket>();
  const mutation = useEnrolmentMutation(csrf);
  if (result.state === 'loading') return <p role="status">Loading enrolment…</p>;
  if (result.state === 'error') return <ScheduleError message={result.message} retry={retry} />;
  const ticket = updated ?? result.value.enrolment;
  const session = result.value.session;
  return <>
    <CoachingHero label="My training" title="Enrolment details" />
    <Link className="coaching-link" to="/account/training">All my training</Link>
    <SessionLinks session={session} />
    <div className="training-layout">
      <SessionCard session={session} />
      <section className="training-panel"><h2>Your enrolment</h2><TicketStatus ticket={ticket} />
        {ticket.attendance && <p>Attendance · {attendanceLabels[ticket.attendance.status]}
          {ticket.attendance.localCheckedInAt && <time dateTime={ticket.attendance.localCheckedInAt}>
            {' · '}{ticket.attendance.localCheckedInAt.slice(11, 16)} venue time
          </time>}</p>}
        {updated && <p role="status">{updated.status === 'withdrawn' ? 'Waitlist place withdrawn.' : 'Enrolment cancelled.'}</p>}
        {ticket.canCancel && <Confirm label={ticket.status === 'waitlisted' ? 'Withdraw from waitlist' : 'Cancel enrolment'}
          title={ticket.status === 'waitlisted' ? 'Confirm waitlist withdrawal' : 'Confirm enrolment cancellation'}
          reason="optional" busy={mutation.busy} error={mutation.error?.message} reset={mutation.clear}
          execute={async (reason) => {
            const result = await mutation.run<Written>(path, 'PATCH', { reason });
            if (!result) return false;
            setUpdated(result.enrolment);
            return true;
          }}><p>Your place in this session will be released.</p></Confirm>}
      </section>
    </div>
  </>;
}

function StaffRoster({ reference, csrf }: { reference: string; csrf: string }) {
  const base = 'staff/enrolment/sessions/' + reference + '/';
  const [revision, reload] = useState(0);
  const [filters, setFilters] = useState({ q: '', status: '' });
  const [message, setMessage] = useState('');
  const [customer, setCustomer] = useState<{ id: number; name: string }>();
  const request = useRequest(coachingPath(base, { ...filters, rev: String(revision) }), loadRoster);
  const roster = request.result.state === 'ready' ? request.result.value : request.previous;
  const mutation = useEnrolmentMutation(csrf);
  const lookup = useEnrolmentMutation(csrf);
  const notify = (message: string) => { setMessage(message); reload((state) => state + 1); };
  if (request.result.state === 'error' && !roster) return <ScheduleError message={request.result.message} retry={request.retry} />;
  if (!roster) return <p role="status">Loading enrolment roster…</p>;
  function saveLimit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const capacity = Number(new FormData(event.currentTarget).get('capacity'));
    void mutation.run(base, 'PATCH', { capacity }, false).then((result) => { if (result) notify('Capacity updated.'); });
  }
  function findCustomer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setCustomer(undefined);
    const email = String(new FormData(event.currentTarget).get('email'));
    void lookup.run<{ customer: { id: number; name: string } }>(base + 'lookup/', 'POST', { email }, false)
      .then((result) => { if (result) setCustomer(result.customer); });
  }
  return <>
    <CoachingHero label="SportSync operations" title="Enrolment roster" />
    <Link className="coaching-link" to="/staff/coaching/schedule">Operational calendar</Link>
    {message && <p role="status">{message}</p>}
    {mutation.error && <p role="alert">{mutation.error.message}</p>}
    {request.result.state === 'error' && <ScheduleError message={request.result.message} retry={request.retry} />}
    <div className="training-layout">
      <SessionCard session={roster.session} />
      <section className="training-panel"><h2>Capacity</h2>
        <p>{roster.availability.confirmedCount} confirmed · {availabilityLabel(roster.availability)}</p>
        <p className="coaching-meta">Facility limit {roster.facilityLimit}</p>
        {roster.session.timing === 'upcoming' && ['scheduled', 'draft'].includes(roster.session.status) &&
          <form onSubmit={saveLimit} className="training-form">
            <label>Enrolment capacity<input key={roster.availability.capacity} name="capacity" type="number" min={1} max={roster.facilityLimit}
              required defaultValue={roster.availability.capacity ?? ''} /></label>
            <div><button className="button" disabled={mutation.busy}>Save capacity</button></div>
          </form>}
      </section>
    </div>
    {roster.availability.open && <section className="coaching-section training-panel"><h2>Staff-assisted enrolment</h2>
      <form onSubmit={findCustomer} className="training-form">
        <label>Customer email<input type="email" name="email" required maxLength={254} onChange={() => setCustomer(undefined)} /></label>
        <div><button className="button button--ghost" disabled={lookup.busy}>Find verified customer</button></div>
      </form>
      {lookup.error && <p role="alert">{lookup.error.message}</p>}
      {customer && <div className="coaching-actions"><p>{customer.name}</p>
        <EnrolControl availability={roster.availability} busy={mutation.busy} error={mutation.error?.message} clear={mutation.clear} execute={async (action) => {
          const result = await mutation.run<Written>(base, 'POST', { action, customerId: customer.id });
          if (!result) { reload((value) => value + 1); return false; }
          setCustomer(undefined);
          notify(result.enrolment.status === 'confirmed' ? 'Customer enrolment confirmed.' : 'Customer waitlist place saved.');
          return true;
        }} /></div>}
    </section>}
    <section className="coaching-section"><h2>Participants and waitlist</h2>
      <form className="coaching-filters" role="search" aria-label="Find roster entries" onSubmit={(event) => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        setFilters({ q: String(data.get('q')).trim(), status: String(data.get('status')) });
      }}>
        <label>Search participant<input name="q" type="search" maxLength={120} /></label>
        <label>Enrolment status<select name="status" defaultValue=""><option value="">All statuses</option>
          {Object.entries(enrolmentStatuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <button className="button button--ghost">Apply roster filters</button>
      </form>
      {request.result.state === 'loading' && <p role="status">Refreshing roster…</p>}
      {roster.results.length ? <div className="coaching-table-frame" tabIndex={0} role="region" aria-label="Enrolment roster">
        <table className="coaching-table"><caption>Session enrolments</caption>
          <thead><tr><th scope="col">Participant</th><th scope="col">Status</th><th scope="col">History</th><th scope="col">Actions</th></tr></thead>
          <tbody>{roster.results.map((item) => <tr key={item.reference}>
            <th scope="row">{item.customerName}</th><td><TicketStatus ticket={item} /></td>
            <td><RosterHistory item={item} /></td>
            <td>{item.canCancel && <Confirm label={'Cancel place for ' + item.customerName} title={'Cancel place for ' + item.customerName}
              reason="required" busy={mutation.busy} error={mutation.error?.message} reset={mutation.clear}
              execute={async (reason) => {
                const result = await mutation.run(base + 'enrolments/' + item.reference + '/', 'PATCH', { reason });
                if (!result) return false;
                notify('Customer place cancelled.');
                return true;
              }}><p>If an eligible customer is waiting, cancellation of a confirmed seat may promote them.</p></Confirm>}</td>
          </tr>)}</tbody>
        </table>
      </div> : <p>No enrolments match these filters.</p>}
    </section>
  </>;
}

function RosterHistory({ item }: { item: RosterTicket }) {
  return <details><summary>History</summary><ol className="training-events">
    {item.events.map((event, index) => <li key={event.at + index}>
      <strong>{enrolmentStatuses[event.to]}</strong> · <time dateTime={event.at}>{event.at.slice(0, 16).replace('T', ' ')} UTC</time>
      {event.reason && <p>{event.reason}</p>}
    </li>)}
  </ol></details>;
}

function CoachRoster({ reference }: { reference: string }) {
  const { result, retry } = useRequest(reference, loadCoach);
  if (result.state === 'loading') return <p role="status">Loading confirmed participants…</p>;
  if (result.state === 'error') return <ScheduleError message={result.message} retry={retry} />;
  const { session, confirmedCount, participants } = result.value;
  return <>
    <CoachingHero label="Coaching account" title="Participant roster" />
    <Link className="coaching-link" to="/account/coaching">My coaching schedule</Link>
    <Link className="coaching-link" to={'/account/coaching/attendance/' + reference}>Record attendance</Link>
    <div className="training-layout"><SessionCard session={session} /><section className="training-panel">
      <h2>Confirmed participants</h2><p>{confirmedCount} confirmed</p>
      {participants.length > 0 && <ul>{participants.map((item, index) => <li key={item.name + index}>{item.name}</li>)}</ul>}
    </section></div>
  </>;
}

export default function Training() {
  const { pathname } = useLocation();
  const { reference } = useParams();
  const { session, loading, error, refresh } = useIdentity();
  const user = session?.user;
  const publicRoute = pathname.startsWith('/training/');
  const staff = pathname.startsWith('/staff/');
  const coach = pathname.startsWith('/account/coaching/');
  if (!publicRoute && !user && !loading && !error) return <Navigate replace to={'/login?next=' + encodeURIComponent(pathname)} />;
  if (!publicRoute && user && !user.emailVerified) return <Navigate replace to="/verify-email" />;
  return <div className="wrap coaching-page">
    {publicRoute && reference ? <PublicSession key={reference} reference={reference} />
      : loading ? <p role="status">Checking account access…</p>
        : error ? <ScheduleError message={error} retry={() => void refresh()} />
          : user && session && (staff ? canManageCoaching(user) : coach ? isCoach(user) : isCustomer(user))
            ? staff && reference ? <StaffRoster key={reference} reference={reference} csrf={session.csrfToken} />
              : coach && reference ? <CoachRoster reference={reference} />
                : reference ? <EnrolmentDetail key={reference} reference={reference} csrf={session.csrfToken} /> : <TrainingDashboard />
            : <p role="alert">Your account does not have access to this training workspace.</p>}
  </div>;
}
