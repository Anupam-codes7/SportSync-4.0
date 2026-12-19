import type { PointerEvent } from 'react';
import { Link } from 'react-router-dom';
import { Brand } from '../components/Brand';
import { Icon } from '../components/Icon';
import { ReceiptPrinter } from '../components/ReceiptPrinter';
import { dateLabel } from '../facilities/dates';
import { slotTime, type Slot } from '../facilities/data';
import { detailPath, historyPath, type Reservation } from './api';
import './reservation.css';

export function timeRange(slot: Slot) {
  const startOffset = slot.localStartsAt.slice(-6);
  const endOffset = slot.localEndsAt.slice(-6);
  return startOffset === endOffset
    ? `${slotTime(slot.localStartsAt)}–${slotTime(slot.localEndsAt)} · UTC${startOffset}`
    : `${slotTime(slot.localStartsAt)} UTC${startOffset} – ${slotTime(slot.localEndsAt)} UTC${endOffset}`;
}

export function localInstant(value: string, zone: string) {
  try {
    return new Intl.DateTimeFormat('en-IN', {
      dateStyle: 'medium', timeStyle: 'short', hourCycle: 'h23', timeZone: zone,
    }).format(new Date(value));
  } catch {
    return new Date(value).toISOString().slice(0, 16).replace('T', ' ') + ' UTC';
  }
}

export function BookingData({ date, slot, zone }: { date: string; slot: Slot; zone: string }) {
  return <dl className="reservation-data">
    <div><dt>Date</dt><dd><time dateTime={date}>{dateLabel(date)}</time></dd></div>
    <div><dt>Time</dt><dd>{timeRange(slot)}</dd></div>
    <div><dt>Venue time zone</dt><dd>{zone}</dd></div>
  </dl>;
}

export function TrackProgress({ step }: { step: 0 | 1 | 2 }) {
  return <ol className="booking-track" aria-label="Booking progress" data-step={step}>
    {['Select', 'Review', 'Confirmed'].map((label, index) => <li key={label}
      aria-current={step === index ? 'step' : undefined} data-complete={step > index || undefined}>
      <span aria-hidden="true">{step > index ? '✓' : index + 1}</span>{label}
      {step > index && <span className="sr-only"> completed</span>}
    </li>)}
  </ol>;
}

export function cardLight(event: PointerEvent<HTMLElement>) {
  if (event.pointerType !== 'mouse' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const { left, top } = event.currentTarget.getBoundingClientRect();
  event.currentTarget.style.setProperty('--card-x', `${event.clientX - left}px`);
  event.currentTarget.style.setProperty('--card-y', `${event.clientY - top}px`);
}

export function Receipt({ data, animate = false, fromBooking = false }: { data: Reservation; animate?: boolean; fromBooking?: boolean }) {
  const confirmed = data.status === 'confirmed';
  return <div className="reservation-confirmation" data-animate={animate && confirmed}>
    <ReceiptPrinter />
    <article className="receipt-paper" aria-label={confirmed ? 'Print-ready confirmation' : 'Reservation record'}>
      <header className="receipt-heading">
        <Brand tone="dark" variant="navigation" />
        <span className={'receipt-seal ' + data.status} aria-hidden="true">{confirmed ? '✓' : '×'}</span>
      </header>
      <h2>{confirmed ? 'Reservation confirmation' : 'Reservation record'}</h2>
      <p className={'reservation-status ' + data.status}>{confirmed ? 'Confirmed' : 'Cancelled'}</p>
      <p className="receipt-reference"><span>Booking reference</span><strong>{data.reference}</strong></p>
      <h3>{data.facility.name}</h3><p>{data.venue.name}</p>
      <BookingData date={data.date} slot={data} zone={data.timeZone} />
      {confirmed ? <p>Customer cancellation deadline <strong>{localInstant(data.cancelUntil, data.timeZone)}</strong>.</p>
        : <p>Cancelled {data.cancelledAt && localInstant(data.cancelledAt, data.timeZone)}.
          {data.cancellationReason && <> Reason: {data.cancellationReason}</>}</p>}
      <div className="receipt-footer"><b>TRAIN. COMPETE. EXCEL.</b><span>No payment collected</span></div>
    </article>
    <div className="reservation-actions receipt-actions">
      {fromBooking && <Link to={detailPath(data.reference)} className="button">View reservation <Icon name="diagonal" /></Link>}
      <Link to={historyPath}>My reservations</Link>
      <Link to="/facilities">Explore more facilities</Link>
      {confirmed && <button type="button" className="button button--ghost" onClick={() => window.print()}>Print confirmation</button>}
    </div>
  </div>;
}
