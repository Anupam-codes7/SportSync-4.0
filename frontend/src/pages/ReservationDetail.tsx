import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import { bookingDays, dateLabel } from '../facilities/dates';
import { facilityResource } from '../facilities/data';
import { useIdentity } from '../identity/Session';
import { authPath, cancelReservation, detailPath, getReservation, historyPath, isCustomer, ReservationError, sessionIssues, type Reservation } from '../reservations/api';
import { localInstant, Receipt, timeRange } from '../reservations/Presentation';
import { usePrivateRead } from '../reservations/usePrivateRead';

function Cancellation({ data, update }: { data: Reservation; update: (data: Reservation) => void }) {
  const { session, loading, refresh } = useIdentity();
  const dialog = useRef<HTMLDialogElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const dismiss = useRef<HTMLButtonElement>(null);
  const locked = useRef(false);
  const attempt = useRef<{ reason: string; key: string } | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [reason, setReason] = useState('');
  const [notice, setNotice] = useState('');
  const [uncertain, setUncertain] = useState(false);
  const [pastCutoff, setPastCutoff] = useState(false);
  const deadline = localInstant(data.cancelUntil, data.timeZone);
  const eligible = !pastCutoff && Date.now() <= Date.parse(data.cancelUntil) && Date.now() < Date.parse(data.startsAt);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (locked.current || !session?.csrfToken || !isCustomer(session.user) || loading) return;
    const intended = attempt.current ?? { key: crypto.randomUUID(), reason: reason.trim() };
    attempt.current = intended;
    locked.current = true;
    setBusy(true);
    setNotice('');
    try {
      const result = await cancelReservation(data.reference, intended.reason, intended.key, session.csrfToken);
      dialog.current?.close();
      update(result);
    } catch (failure) {
      const error = failure instanceof ReservationError ? failure : new ReservationError('Cancellation is temporarily unavailable.', 'unavailable', true);
      if (sessionIssues.includes(error.code)) void refresh();
      if (error.code === 'cancellation_cutoff') {
        setPastCutoff(true);
        setUncertain(false);
        attempt.current = undefined;
      } else if (error.uncertain || uncertain) {
        setUncertain(true);
      } else {
        attempt.current = undefined;
      }
      setNotice(error.message);
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }

  return <section className="cancellation-section" aria-labelledby="cancellation-heading">
    <h2 id="cancellation-heading" tabIndex={-1}>Cancellation</h2>
    <p>{eligible ? `You can cancel through ${deadline} (${data.timeZone}).` : 'The customer cancellation deadline has passed.'}</p>
    {(eligible || uncertain) && <button className="button button--ghost" type="button" ref={trigger} onClick={() => {
      dialog.current?.showModal();
      dismiss.current?.focus();
    }}>
      Cancel reservation
    </button>}
    <dialog ref={dialog} className="cancellation-dialog" aria-labelledby="cancel-title"
      onCancel={(event) => { if (busy) event.preventDefault(); }}
      onClose={() => { if (trigger.current) trigger.current.focus(); else document.getElementById('cancellation-heading')?.focus(); }}>
      <form onSubmit={(event) => void submit(event)}>
        <h2 id="cancel-title">Cancel this reservation?</h2>
        <p className="reservation-code">{data.reference}</p>
        <p><strong>{data.facility.name}</strong> · {dateLabel(data.date)} · {timeRange(data)}</p>
        <p>The deadline is {deadline} ({data.timeZone}). A completed cancellation releases the slot.</p>
        <label>Reason (optional)<textarea maxLength={200} rows={3} value={reason} disabled={busy || uncertain || pastCutoff}
          onChange={(event) => setReason(event.target.value)} /></label>
        {(notice || uncertain) && <div role="alert" className="reservation-alert">
          {uncertain && <p>We couldn’t confirm the cancellation. Retry with the same request or check the reservation after reloading.</p>}
          {notice && <p>{notice}</p>}
          {uncertain && <Link to={historyPath}>Check My reservations</Link>}
        </div>}
        <div className="reservation-actions">
          <button type="button" ref={dismiss} className="button button--ghost" disabled={busy} onClick={() => dialog.current?.close()}>
            {uncertain || pastCutoff ? 'Close dialog' : 'Keep reservation'}
          </button>
          <button type="submit" className="button" disabled={busy || loading || pastCutoff || !session?.user}>
            {busy ? 'Cancelling…' : uncertain ? 'Retry same cancellation' : 'Confirm cancellation'}
          </button>
        </div>
        {busy && <p role="status">Submitting your cancellation…</p>}
      </form>
    </dialog>
  </section>;
}

function Record({ reference }: { reference: string }) {
  const { result, retry } = usePrivateRead(reference, getReservation);
  const [cancelled, setCancelled] = useState<Reservation>();
  const heading = useRef<HTMLHeadingElement>(null);
  const data = cancelled ?? (result.state === 'ready' ? result.value : undefined);
  const isCancelled = data?.status === 'cancelled';
  useEffect(() => { if (cancelled) heading.current?.focus(); }, [cancelled]);
  const facility = data ? facilityResource(data.venue.slug, data.facility.slug) : undefined;
  return <div className="booking-page reservation-detail wrap">
    <Link className="facility-back" to={historyPath}>Back to My reservations</Link>
    <h1 ref={heading} tabIndex={-1}>{isCancelled ? 'Reservation cancelled' : 'Your reservation'}</h1>
    {cancelled && <p role="status">Reservation cancelled. The slot has been released.</p>}
    {result.state === 'loading' && !data && <p role="status">Loading reservation…</p>}
    {result.state === 'error' && !data && <div className="reservation-alert"><p role="alert">{result.message}</p>
      <button className="button button--ghost" onClick={() => { retry(); heading.current?.focus(); }}>Try again</button></div>}
    {data && <>
      <Receipt data={data} />
      {data.status === 'confirmed' && <Cancellation data={data} update={setCancelled} />}
      {data.status === 'cancelled' && facility && <p>See current availability to book another slot within {bookingDays} days.
        {' '}<Link to={facility + '/book'}>Check facility availability</Link></p>}
    </>}
  </div>;
}

export default function ReservationDetail() {
  const { reference = '' } = useParams();
  const { session, error, refresh } = useIdentity();
  const user = session?.user;
  const next = detailPath(reference);
  if (user && isCustomer(user)) return <Record key={user.id + ':' + reference} reference={reference} />;
  return <div className="booking-page wrap">
    <h1>Your reservation</h1>
    {error ? <div role="alert"><p>{error}</p><button type="button" className="button" onClick={() => void refresh()}>Retry session check</button></div>
      : !session ? <p role="status">Checking your session…</p>
        : !user ? <Link className="button" to={authPath('login', next)}>Sign in to view reservation</Link>
          : !user.emailVerified ? <Link className="button" to={authPath('verify-email', next)}>Verify email to continue</Link>
            : <p>Reservations are available for active customer accounts.</p>}
  </div>;
}
