import { useRef } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { Icon } from '../components/Icon';
import { bookingPath, facilityResource, getFacility } from '../facilities/data';
import { FacilityPhoto } from '../facilities/Presentation';
import { detailPath, getHistory, isCustomer, type Reservation } from './api';
import { BookingData, cardLight } from './Presentation';
import { usePrivateRead } from './usePrivateRead';
import type { User } from '../identity/api';
import '../pages/facility-discovery.css';

function ReservationCard({ item }: { item: Reservation }) {
  const { result } = useRequest(facilityResource(item.venue.slug, item.facility.slug), getFacility);
  const facility = result.state === 'ready' ? result.value : undefined;
  return <li className="reservation-card" onPointerMove={cardLight}>
    <div className="reservation-card-image">
      {facility && <FacilityPhoto facility={facility} gallery />}
    </div>
    <div className="reservation-card-copy">
      <p className={'reservation-status ' + item.status}>{item.status === 'confirmed' ? 'Confirmed' : 'Cancelled'}</p>
      <h3>{item.facility.name}</h3><p>{item.venue.name}</p>
      <BookingData date={item.date} slot={item} zone={item.timeZone} />
      <p className="reservation-code">{item.reference}</p>
      <div className="reservation-actions">
        <Link to={detailPath(item.reference)}>View reservation <Icon name="diagonal" /></Link>
        {facility && (item.status === 'cancelled' || Date.parse(item.endsAt) <= Date.now()) &&
          <Link to={bookingPath(facility)}>Book again</Link>}
      </div>
    </div>
  </li>;
}

function HistoryList() {
  const [params, setParams] = useSearchParams();
  const heading = useRef<HTMLHeadingElement>(null);
  const requested = params.get('status');
  const status = requested === 'confirmed' || requested === 'cancelled' ? requested : '';
  const requestedPeriod = params.get('period');
  const period = status !== 'cancelled' && (requestedPeriod === 'upcoming' || requestedPeriod === 'past') ? requestedPeriod : '';
  const offset = Math.min(100_000, Math.max(0, Number.parseInt(params.get('offset') ?? '0', 10) || 0));
  const filters = { ...(status && { status }), ...(period && { period }) };
  const query = new URLSearchParams({ limit: '6', offset: String(offset), ...filters });
  const { result, retry } = usePrivateRead(String(query), getHistory);
  const page = result.state === 'ready' ? result.value : undefined;
  const now = Date.now();
  const groups = [
    { name: 'Upcoming reservations', entries: period === 'upcoming' ? page?.reservations
      : page?.reservations.filter((item) => item.status === 'confirmed' && Date.parse(item.endsAt) > now) },
    { name: 'Past reservations', entries: period === 'past' ? page?.reservations
      : page?.reservations.filter((item) => item.status === 'confirmed' && Date.parse(item.endsAt) <= now) },
    { name: 'Cancelled reservations', entries: page?.reservations.filter((item) => item.status === 'cancelled') },
  ];
  function pageTo(position: number) {
    setParams({ section: 'reservations', ...filters, ...(position && { offset: String(position) }) });
    heading.current?.focus();
  }
  return <section className="reservation-history" aria-labelledby="reservation-history-title">
    <div className="reservation-history-tools">
      <h2 id="reservation-history-title" tabIndex={-1} ref={heading}>Booking history</h2>
      <Link className="button" to="/facilities">Find a facility <Icon name="diagonal" /></Link>
      <label>Status<select value={status} onChange={(event) => setParams({
        section: 'reservations', ...(event.target.value && { status: event.target.value }),
      })}>
        <option value="">All reservations</option><option value="confirmed">Confirmed</option><option value="cancelled">Cancelled</option>
      </select></label>
      {status !== 'cancelled' && <label>When<select value={period} onChange={(event) => setParams({
        section: 'reservations', ...(status && { status }), ...(event.target.value && { period: event.target.value }),
      })}>
        <option value="">Any time</option><option value="upcoming">Upcoming or in progress</option><option value="past">Past</option>
      </select></label>}
    </div>
    {result.state === 'loading' && <p role="status">Loading reservations…</p>}
    {result.state === 'error' && <div className="reservation-alert"><p role="alert">{result.message}</p>
      <button type="button" className="button button--ghost" onClick={() => { retry(); heading.current?.focus(); }}>Try again</button></div>}
    {page && !page.reservations.length && <p role="status">
      {offset ? 'No reservations on this page.' : period ? `No ${period} reservations.`
        : status ? `No ${status} reservations yet.` : 'You don’t have any reservations yet.'}
    </p>}
    {groups.filter((_, index) => !period || index === (period === 'upcoming' ? 0 : 1)).map(({ name, entries }) => entries?.length ? <div className="reservation-category" key={name}>
      <h3>{name}</h3>
      <ul>{entries.map((item) => <ReservationCard item={item} key={item.reference} />)}</ul>
    </div> : null)}
    {page && (page.previousOffset !== null || page.nextOffset !== null) && <nav aria-label="Reservation pages" className="reservation-actions">
      <button type="button" className="button button--ghost" disabled={page.previousOffset === null}
        onClick={() => pageTo(page.previousOffset ?? 0)}>Previous page</button>
      <button type="button" className="button button--ghost" disabled={page.nextOffset === null}
        onClick={() => pageTo(page.nextOffset ?? 0)}>Next page</button>
    </nav>}
  </section>;
}

export default function History({ user }: { user: User }) {
  return isCustomer(user) ? <HistoryList key={user.id} /> : <p>Booking history is available for active customer accounts.</p>;
}
