import { useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { Link, Navigate, useParams, useSearchParams } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { Icon } from '../components/Icon';
import { bookingPath, facilityPath, facilityResource, getAvailability, getFacility, slotState, type Facility, type Slot } from '../facilities/data';
import { bookingDays, dateLabel, localToday, shiftDay, validDay } from '../facilities/dates';
import { FacilityFacts, FacilityPhoto } from '../facilities/Presentation';
import { useIdentity } from '../identity/Session';
import { authPath, createReservation, detailPath, getReservation, historyPath, isCustomer, ReservationError, sessionIssues, type Reservation } from '../reservations/api';
import { BookingData, cardLight, Receipt, timeRange, TrackProgress } from '../reservations/Presentation';
import './facility-discovery.css';

type Intent = { key: string; slot: Slot; expires: number };
type Confirmation = { owner: number; data: Reservation; animate: boolean };
const pendingPrefix = 'sportsync:pending-booking:';

function pendingIntent(scope: string): Intent | undefined {
  try {
    if (!scope) return;
    const data = JSON.parse(sessionStorage.getItem(pendingPrefix + scope) ?? 'null') as Intent | null;
    if (data && data.expires > Date.now() && /^[a-f0-9-]{36}$/.test(data.key) &&
      [data.slot.startsAt, data.slot.endsAt, data.slot.localStartsAt, data.slot.localEndsAt].every((value) =>
        typeof value === 'string' && Number.isFinite(Date.parse(value)))) return data;
  } catch {
    // Booking remains available when the browser disables tab storage.
  }
}

function writeIntent(scope: string, intent?: Intent) {
  try {
    if (intent) sessionStorage.setItem(pendingPrefix + scope, JSON.stringify(intent));
    else sessionStorage.removeItem(pendingPrefix + scope);
  } catch {
    // The current review still holds its key in memory.
  }
}

function DatePicker({ day, today, max, choose, busy }: {
  day: string; today: string; max: string; choose: (day: string) => void; busy: boolean;
}) {
  const monday = shiftDay(day, -((new Date(day + 'T00:00:00Z').getUTCDay() + 6) % 7));
  return <fieldset className="booking-calendar" disabled={busy}>
    <legend>Choose a date</legend>
    <div className="booking-date-tools">
      <button type="button" className="booking-day-nav" aria-label="Previous date" disabled={day <= today}
        onClick={() => choose(shiftDay(day, -1))}><span className="facility-arrow-back"><Icon name="arrow" /></span></button>
      <label>Venue-local date<input type="date" value={day} min={today} max={max} onChange={(event) => choose(event.target.value)} /></label>
      <button type="button" className="booking-day-nav" aria-label="Next date" disabled={day >= max}
        onClick={() => choose(shiftDay(day, 1))}><Icon name="arrow" /></button>
    </div>
    <div className="booking-week" role="group" aria-label="Days this week">
      {Array.from({ length: 7 }, (_, index) => shiftDay(monday, index)).map((value) => {
        const weekday = dateLabel(value, { weekday: 'short' });
        const monthAndYear = dateLabel(value, { month: 'long', year: 'numeric' });
        return <button type="button" key={value} disabled={value < today || value > max}
          aria-current={today === value ? 'date' : undefined} aria-pressed={value === day} onClick={() => choose(value)}>
          <span>{weekday}</span>{' '}<strong>{Number(value.slice(-2))}</strong><span className="sr-only"> {monthAndYear}</span>
        </button>;
      })}
    </div>
  </fieldset>;
}

function BookingFlow({ facility, today, confirmation, onCommit }: {
  facility: Facility; today: string; confirmation?: Confirmation; onCommit: (confirmation: Confirmation) => void;
}) {
  const { session, loading, error: sessionError, refresh } = useIdentity();
  const user = session?.user;
  const [params, setParams] = useSearchParams();
  const max = shiftDay(today, bookingDays);
  const param = params.get('date');
  const day = validDay(param, today, max) ? param : today;
  const scope = user && isCustomer(user) ? `${user.id}:${facilityPath(facility)}:${day}` : '';
  const [selection, setSelection] = useState<{ day: string; slot: Slot }>();
  const [review, setReview] = useState(false);
  const [attempt, setAttempt] = useState<{ scope: string; intent?: Intent }>();
  const [version, setVersion] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const lock = useRef(false);
  const focus = useRef<HTMLHeadingElement>(null);
  const slotHeading = useRef<HTMLHeadingElement>(null);
  const request = useRequest(facilityPath(facility) + '?' + day + '?' + version, getAvailability);
  const availability = request.result.state === 'ready' ? request.result.value : undefined;
  const restored = useMemo(() => pendingIntent(scope), [scope]);
  const pending = attempt?.scope === scope ? attempt.intent : restored;
  const chosen = selection?.day === day ? availability?.slots.find((slot) => slot.bookable && slot.startsAt === selection.slot.startsAt) : undefined;
  const slot = pending?.slot ?? chosen;
  const committed = confirmation?.owner === user?.id ? confirmation : undefined;
  const stage = committed ? 2 : slot && (review || pending) ? 1 : 0;
  const next = bookingPath(facility, day);
  useEffect(() => {
    if (stage > 0) focus.current?.focus();
  }, [stage]);

  function chooseDay(value: string) {
    if (busy || !validDay(value, today, max) || value === day) return;
    setParams({ date: value });
    setSelection(undefined);
    setReview(false);
    setNotice('');
  }

  async function submit() {
    if (lock.current || !slot || !scope || !session?.csrfToken || !user) return;
    const intent = pending ?? { key: crypto.randomUUID(), slot, expires: Date.now() + 7 * 86_400_000 };
    lock.current = true;
    setBusy(true);
    setNotice('');
    writeIntent(scope, intent);
    const clear = () => {
      writeIntent(scope);
      setAttempt({ scope });
    };
    try {
      const result = await createReservation({
        venueSlug: facility.venue.slug, facilitySlug: facility.slug, startsAt: intent.slot.startsAt,
      }, intent.key, session.csrfToken);
      const data = result.replay ? await getReservation(result.value.reference, AbortSignal.timeout(10_000)) : result.value;
      clear();
      onCommit({ owner: user.id, data, animate: !result.replay });
      setParams({ date: day, reservation: data.reference }, { replace: true });
    } catch (failure) {
      const error = failure instanceof ReservationError ? failure : new ReservationError('The booking service could not be reached.', 'unavailable', true);
      if (sessionIssues.includes(error.code)) void refresh();
      const conflict = ['slot_ineligible', 'slot_occupied', 'booking_window', 'facility_not_found',
        'reservation_conflict', 'training_conflict', 'event_conflict'].includes(error.code);
      if (error.uncertain || (pending && !conflict) || error.code === 'reservation_not_found') {
        setAttempt({ scope, intent });
        setNotice(error.message);
      } else {
        clear();
        setNotice(error.message);
        if (conflict) {
          setSelection(undefined);
          setReview(false);
          setVersion((current) => current + 1);
          slotHeading.current?.focus();
        }
      }
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  if (committed) return <div className="booking-page wrap booking-done">
    {committed.data.status === 'confirmed' && <TrackProgress step={2} />}
    <h1 tabIndex={-1} ref={focus}>{committed.data.status === 'confirmed' ? 'Reservation confirmed' : 'Reservation cancelled'}</h1>
    <Receipt data={committed.data} animate={committed.animate} fromBooking />
  </div>;

  return <div className="booking-page wrap">
    <Link className="facility-back" to={facilityPath(facility) + '?date=' + day + '#availability'}>Back to facility</Link>
    <header className="booking-hero">
      <div className="booking-hero-copy">
        <p className="facility-kicker">{facility.isSynthetic ? 'Demo facility' : 'Facility booking'} · {facility.venue.name}</p>
        <h1>Book {facility.name}</h1>
        <FacilityFacts facility={facility} />
      </div>
      <FacilityPhoto facility={facility} />
    </header>
    <TrackProgress step={stage} />
    <div className="booking-layout">
      <div className="booking-selection">
        <DatePicker day={day} today={today} max={max} choose={chooseDay} busy={busy || !!pending} />
        {param && param !== day && <p role="status" className="booking-muted">That date is outside the booking window. Showing venue-local today.</p>}
        <section className="booking-slot-stage" aria-labelledby="booking-slots">
          <h2 id="booking-slots" tabIndex={-1} ref={slotHeading}>Choose a time</h2>
          <p className="booking-muted">{facility.timeZone} · {facility.slotMinutes} minutes per slot</p>
          {notice && !pending && <p className="reservation-alert" role="alert">{notice}</p>}
          {request.result.state === 'loading' && <>
            <p role="status">Loading available times…</p>
            <div className="booking-skeleton" aria-hidden="true">{Array.from({ length: 6 }, (_, index) => <span key={index} />)}</div>
          </>}
          {request.result.state === 'error' && <div className="reservation-alert"><p role="alert">{request.result.message}</p>
            <button className="button button--ghost" type="button" onClick={() => { request.retry(); slotHeading.current?.focus(); }}>Try again</button>
          </div>}
          {availability && <>
            <p role="status" className="booking-muted">{availability.status === 'closed' ? 'This facility is closed on the selected date.'
              : availability.status === 'no_slots' ? 'No scheduled slots remain. Elapsed times and schedule blocks are excluded.'
                : `${availability.bookableCount} bookable ${availability.bookableCount === 1 ? 'slot' : 'slots'}. Availability is checked again at confirmation.`}</p>
            <div className="booking-slots" role="group" aria-label="Time slots">
              {availability.slots.map((entry, index) => <button key={entry.startsAt} type="button"
                style={{ '--slot-index': Math.min(index, 8) } as CSSProperties}
                disabled={!entry.bookable || busy || !!pending}
                aria-pressed={slot?.startsAt === entry.startsAt} data-occupied={entry.occupied}
                onClick={() => { setSelection({ slot: entry, day }); setReview(false); setNotice(''); }}>
                <strong>{timeRange(entry)}</strong>
                <span>{slotState(entry)}{slot?.startsAt === entry.startsAt && <span aria-hidden="true"> · Selected</span>}</span>
              </button>)}
            </div>
          </>}
          {slot && <a className="booking-review-jump" href="#booking-summary-title">
            View selected time <Icon name="diagonal" size={16} />
          </a>}
        </section>
      </div>
      <section className="booking-summary" data-review={stage === 1 || undefined} onPointerMove={cardLight} aria-labelledby="booking-summary-title">
        <h2 id="booking-summary-title" tabIndex={-1} ref={stage === 1 ? focus : undefined}>
          {stage === 1 ? 'Review reservation' : 'Booking summary'}
        </h2>
        <h3>{facility.name}</h3><p>{facility.venue.name}</p>
        {slot ? <div className="booking-summary-change" key={slot.startsAt}>
          <BookingData date={day} slot={slot} zone={facility.timeZone} />
          <p>{Math.round((Date.parse(slot.endsAt) - Date.parse(slot.startsAt)) / 60_000)} minutes</p>
        </div> : <p>Choose an available time to review your booking.</p>}
        <ul className="booking-policies">
          <li>Book one slot up to 30 venue-local days ahead, with at least 30 minutes’ notice.</li>
          <li>Cancel at least two hours before the start. Bookings within two hours cannot be cancelled by the customer.</li>
          <li>No charge for this reservation. A confirmed slot needs no payment or refund.</li>
        </ul>
        {pending && <div className="reservation-alert" role="alert">
          <p>We couldn’t confirm the outcome. Check My reservations or retry this same request.</p>
          {notice && <p>{notice}</p>}
          <Link to={historyPath}>My reservations</Link>
        </div>}
        {loading ? <p role="status">Checking your session…</p> : sessionError ?
          <button className="button button--ghost" onClick={() => void refresh()}>Retry session check</button> :
          !user ? <Link className="button" to={authPath('login', next)}>Sign in to book</Link> :
          !user.emailVerified ? <Link className="button" to={authPath('verify-email', next)}>Verify email to book</Link> :
          !isCustomer(user) ? <p>Book with an active customer account.</p> : stage === 0 ?
            <button className="button" disabled={!slot} onClick={() => setReview(true)}>Review reservation</button> :
            <div className="reservation-actions">
              <button className="button" disabled={busy} onClick={() => void submit()}>
                {busy ? 'Confirming…' : pending ? 'Retry same request' : 'Confirm reservation'}
              </button>
              {!pending && <button className="button button--ghost" disabled={busy} onClick={() => { setReview(false); slotHeading.current?.focus(); }}>Change slot</button>}
            </div>}
        {busy && <p role="status">Submitting your reservation…</p>}
      </section>
    </div>
  </div>;
}

function Schedule({ facility, confirmation, onCommit }: {
  facility: Facility; confirmation?: Confirmation; onCommit: (value: Confirmation) => void;
}) {
  let today: string;
  try {
    today = localToday(facility.timeZone);
  } catch {
    return <div className="booking-page wrap"><h1>Book {facility.name}</h1>
      <p role="alert">The venue’s time zone is unavailable. Booking times cannot be displayed.</p>
      <Link to={facilityPath(facility)}>View facility</Link>
    </div>;
  }
  return <BookingFlow facility={facility} today={today} confirmation={confirmation} onCommit={onCommit} />;
}

export default function Booking() {
  const { venueSlug = '', facilitySlug = '' } = useParams();
  const [params] = useSearchParams();
  const { session } = useIdentity();
  const [confirmation, setConfirmation] = useState<Confirmation>();
  const path = facilityResource(venueSlug, facilitySlug);
  const request = useRequest(path, getFacility);
  const reference = params.get('reservation');
  const presented = confirmation && confirmation.owner === session?.user?.id && confirmation.data.reference === reference
    ? confirmation : undefined;
  if (reference && /^SS-[0-9A-F]{32}$/.test(reference) && !presented) {
    return <Navigate to={detailPath(reference)} replace />;
  }
  if (request.result.state === 'ready' && request.result.value) return <Schedule facility={request.result.value}
    confirmation={presented} onCommit={setConfirmation} key={path} />;
  return <div className="booking-page wrap">
    <h1>Book a facility</h1>
    {request.result.state === 'loading' && <div className="booking-loading" role="status">Loading facility…</div>}
    {request.result.state === 'error' && <><p role="alert">{request.result.message}</p>
      <button type="button" className="button button--ghost" onClick={request.retry}>Try again</button></>}
    {request.result.state === 'ready' && <p>Facility unavailable. <Link to="/facilities">Explore facilities</Link></p>}
  </div>;
}
