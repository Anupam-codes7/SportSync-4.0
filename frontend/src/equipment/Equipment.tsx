import { lazy, Suspense, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link, Navigate, useLocation, useParams, useSearchParams } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { CoachingFilters, CoachingHero } from '../coaching/Public';
import { ScheduleError } from '../coaching/Schedules';
import { useIdentity } from '../identity/Session';
import { isCustomer } from '../reservations/api';
import { read, readEquipmentCatalogue, readEquipmentDetail, search, staffEquipment, useEquipmentWrite, type Rental, type Stock } from './api';
import { SpinViewer } from './SpinViewer';
import './equipment.css';

const Staff = lazy(() => import('./StaffEquipment'));
const owned = (key: string, signal: AbortSignal) => read<{ results: Rental[] }>('me/rentals/?revision=' + key, signal);
const links = (key: string, signal: AbortSignal) => key ? read<{
  reservations: { reference: string; name: string; startsAt: string }[]; enrolments: { reference: string; name: string; startsAt: string }[];
}>(search('me/commitments/', { venue: key }), signal) : Promise.resolve(null);

export function EquipmentState({ result, retry }: {
  result: { state: 'loading' } | { state: 'error'; message: string }; retry: () => void;
}) {
  return result.state === 'loading' ? <p role="status">Loading equipment…</p> : <ScheduleError message={result.message} retry={retry} />;
}

export function LoanConfirmation({ label, title, disabled, children, execute, error }: {
  label: string; title: string; disabled?: boolean; children: ReactNode; execute: () => Promise<boolean>; error?: string;
}) {
  const window = useRef<HTMLDialogElement>(null);
  const back = useRef<HTMLButtonElement>(null);
  const [working, setWorking] = useState(false);
  async function confirm() {
    setWorking(true);
    try { if (await execute()) window.current?.close(); } finally { setWorking(false); }
  }
  return <>
    <button type="button" className="button" disabled={disabled} onClick={() => { window.current?.showModal(); back.current?.focus(); }}>{label}</button>
    <dialog className="equipment-dialog" ref={window} aria-label={title} onCancel={(event) => { if (working) event.preventDefault(); }}>
      <h2>{title}</h2>{children}
      {error && <p role="alert">{error}</p>}
      <div className="coaching-actions">
        <button type="button" ref={back} className="button button--ghost" disabled={working} onClick={() => window.current?.close()}>Back</button>
        <button type="button" className="button" disabled={working} onClick={() => void confirm()}>Confirm</button>
      </div>
    </dialog>
  </>;
}

function Catalogue() {
  const [params] = useSearchParams();
  const request = useRequest(search('', Object.fromEntries(params)), readEquipmentCatalogue);
  const data = request.result.state === 'ready' ? request.result.value : request.previous;
  return <>
    <CoachingHero label="Equipment catalogue" title="Gear for your session" action={<Link className="button button--ghost" to="/account/equipment">My equipment</Link>}>
      Browse venue gear and check availability for a non-financial demonstration loan.
    </CoachingHero>
    <CoachingFilters label="Equipment filters" placeholder="Equipment name or keyword" fields={[
      { name: 'sport', label: 'Sport', options: data?.sports.map(({ slug, name }) => [slug, name]) ?? [] },
      { name: 'category', label: 'Category', options: data?.categories.map((value) => [value, value]) ?? [] },
      { name: 'venue', label: 'Venue', options: data?.venues.map(({ slug, name }) => [slug, name]) ?? [] },
    ]} />
    {request.result.state !== 'ready' ? <EquipmentState result={request.result} retry={request.retry} />
      : request.result.value.results.length ? <div className="equipment-grid">{request.result.value.results.map((item) =>
        <article className="equipment-card" key={item.reference}>
          <SpinViewer item={item} compact /><div className="equipment-copy">
            <p className="coaching-meta">{item.category} · {item.trackingMode === 'bulk' ? 'Quantity tracked' : 'Asset tracked'}</p>
            <h2><Link className="coaching-link" to={'/equipment/' + item.reference}>{item.name}</Link></h2>
            <p>{item.description}</p>{item.isSynthetic && <p className="coaching-notice">Demonstration equipment</p>}
          </div>
        </article>)}</div> : <p role="status">No equipment matches these filters.</p>}
  </>;
}

function BookingForm({ reference, stocks }: { reference: string; stocks: Stock[] }) {
  const { session } = useIdentity();
  const [venue, setVenue] = useState(stocks[0].venue.slug);
  const [draft, setDraft] = useState<{ start: string; due: string; quantity: number; link: string }>();
  const [confirmed, setConfirmed] = useState<Rental>();
  const [version, refresh] = useState(0);
  const [foreign, setForeign] = useState(false);
  const write = useEquipmentWrite(session?.csrfToken ?? '');
  const selected = stocks.find((item) => item.venue.slug === venue)!;
  const options = useRequest(session?.user && isCustomer(session.user) ? venue : '', links);
  const availability = useRequest(search(reference + '/', draft ? { venue, startsAt: draft.start, dueAt: draft.due, revision: String(version) } : {}), readEquipmentDetail);
  const checked = draft && availability.result.state === 'ready' ? availability.result.value.venues[0] : undefined;
  const linked = options.result.state === 'ready' ? options.result.value : null;
  function check(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setConfirmed(undefined);
    setForeign(false);
    setDraft({ start: String(data.get('start')), due: String(data.get('due')), quantity: Number(data.get('quantity')), link: String(data.get('link') ?? '') });
  }
  async function reserve() {
    if (!draft) return false;
    const [kind, ref] = draft.link.split(':');
    const result = await write.run<{ rental: Rental }>('me/rentals/', {
      stock: selected.reference, startsAt: draft.start, dueAt: draft.due, quantity: draft.quantity, ...(ref ? { [kind]: ref } : {}),
    });
    if (!result) {
      setForeign(true);
      refresh((value) => value + 1);
      return false;
    }
    setConfirmed(result.rental);
    setDraft(undefined);
    refresh((value) => value + 1);
    return true;
  }
  return <section className="training-panel"><h2>Venue availability</h2>
    <form className="training-form" onSubmit={check} onChange={() => { setDraft(undefined); setConfirmed(undefined); }}>
      <label>Venue<select value={venue} onChange={(event) => setVenue(event.target.value)}>
        {stocks.map((row) => <option key={row.reference} value={row.venue.slug}>{row.venue.name}</option>)}
      </select></label>
      <p className="coaching-meta">{selected.venue.timeZone} · Venue-local times</p>
      <label>Collection time<input type="datetime-local" name="start" required /></label>
      <label>Expected return<input type="datetime-local" name="due" required /></label>
      <label>Quantity<input type="number" name="quantity" defaultValue={1} min={1} max={25} required /></label>
      {linked && <label>Link an eligible booking or training session<select name="link" key={venue}>
        <option value="">Standalone equipment loan</option>
        {linked.reservations.map((row) => <option key={row.reference} value={'reservation:' + row.reference}>{row.name} · {new Date(row.startsAt).toLocaleDateString('en-IN', { timeZone: selected.venue.timeZone })}</option>)}
        {linked.enrolments.map((row) => <option key={row.reference} value={'enrolment:' + row.reference}>{row.name} · {new Date(row.startsAt).toLocaleDateString('en-IN', { timeZone: selected.venue.timeZone })}</option>)}
      </select></label>}
      <div><button className="button button--ghost">Check availability</button></div>
    </form>
    {draft && availability.result.state !== 'ready' && <EquipmentState result={availability.result} retry={availability.retry} />}
    {checked && <p className="coaching-badge">{checked.availableQuantity} available for these dates</p>}
    {checked && draft && checked.availableQuantity >= draft.quantity && (!session?.user
      ? <Link className="button" to={'/login?next=' + encodeURIComponent('/equipment/' + reference)}>Sign in to reserve</Link>
      : isCustomer(session.user) ? <LoanConfirmation label="Reserve equipment" title="Confirm equipment reservation"
        execute={reserve} error={write.error} disabled={write.busy}><p>Reserve {draft.quantity} at {selected.venue.name}.</p></LoanConfirmation>
        : <p>Reservations require a verified customer account.</p>)}
    {foreign && write.error && <p role="alert">{write.error}</p>}
    {confirmed && <><p role="status">Equipment reservation confirmed.</p><Link className="coaching-link" to="/account/equipment">View my equipment</Link></>}
  </section>;
}

function Detail({ reference }: { reference: string }) {
  const request = useRequest(reference + '/', readEquipmentDetail);
  if (request.result.state !== 'ready') return <EquipmentState result={request.result} retry={request.retry} />;
  const { item, venues } = request.result.value;
  return <>
    <Link className="coaching-link" to="/equipment">All equipment</Link>
    <CoachingHero label={item.category} title={item.name}>{item.description}</CoachingHero>
    <div className="equipment-detail">
      <div><SpinViewer item={item} />
        <section className="coaching-section"><h2>Specifications</h2>
          {item.brandModel && <p>{item.brandModel}</p>}
          <dl className="coaching-record-meta">{item.specifications.map((part, index) => <div key={index}><dt>{part.label}</dt><dd>{part.value}</dd></div>)}</dl>
          {item.sports.map((sport) => <Link className="coaching-link" key={sport.slug} to={'/sports/' + sport.slug}>{sport.name}</Link>)}
        </section></div>
      {venues.length > 0 && <BookingForm reference={reference} stocks={venues} />}
    </div>
  </>;
}

export function RentalCard({ rental, children }: { rental: Rental; children?: ReactNode }) {
  const time = (value: string) => value.slice(0, 16).replace('T', ' ');
  return <article className="schedule-card">
    <p className="coaching-meta">{rental.venue.name} · {rental.venue.timeZone}</p>
    <h3>{rental.item}</h3>
    <p className="coaching-badge">{rental.overdue ? 'Overdue · awaiting physical return' : rental.status}</p>
    <p>{rental.quantity} reserved · {rental.issuedQuantity} issued · {rental.returnedQuantity} returned</p>
    {rental.damagedReturnedQuantity > 0 && <p>{rental.damagedReturnedQuantity} returned damaged</p>}
    <p>Collection <time dateTime={rental.startsAt}>{time(rental.startsAt)}</time></p>
    <p>Expected return <time dateTime={rental.dueAt}>{time(rental.dueAt)}</time></p>
    {rental.customer && <p>{rental.customer}</p>}
    <div className="coaching-actions">{rental.reservation && !rental.customer && <Link className="coaching-link" to={'/account/reservations/' + rental.reservation}>Linked facility booking</Link>}
      {rental.enrolment && !rental.customer && <Link className="coaching-link" to={'/account/training/' + rental.enrolment}>Linked training</Link>}</div>
    {children}
  </article>;
}

function MyEquipment({ csrf }: { csrf: string }) {
  const [revision, refresh] = useState(0);
  const [message, announce] = useState('');
  const request = useRequest(String(revision), owned);
  const write = useEquipmentWrite(csrf);
  const rows = request.result.state === 'ready' ? request.result.value.results : request.previous?.results;
  return <>
    <CoachingHero label="Athlete account" title="My equipment" action={<Link className="button button--ghost" to="/equipment">Browse equipment</Link>} />
    {message && <p role="status">{message}</p>}
    {request.result.state !== 'ready' && <EquipmentState result={request.result} retry={request.retry} />}
    {rows && ([
      ['Upcoming reservations', rows.filter((item) => item.status === 'reserved')],
      ['Active loans', rows.filter((item) => item.status === 'issued')],
      ['Loan history', rows.filter((item) => !['reserved', 'issued'].includes(item.status))],
    ] as const).map(([title, list]) => <section key={title} className="coaching-section">
      <h2>{title}</h2>{list.length ? <div className="schedule-cards">{list.map((rental) => <RentalCard rental={rental} key={rental.reference}>
        {rental.canCancel && <LoanConfirmation label="Cancel reservation" title="Cancel equipment reservation" error={write.error} execute={async () => {
          const result = await write.run('me/rentals/' + rental.reference + '/cancel/', {}, 'PATCH');
          if (!result) return false;
          announce('Equipment reservation cancelled.'); refresh((value) => value + 1);
          return true;
        }}><p>Release this reservation before physical issue.</p></LoanConfirmation>}
      </RentalCard>)}</div> : <p>No records in this section.</p>}
    </section>)}
  </>;
}

export default function Equipment() {
  const { pathname } = useLocation();
  const { reference } = useParams();
  const { session, loading, error } = useIdentity();
  const publicRoute = pathname.startsWith('/equipment');
  const staff = pathname.startsWith('/staff');
  if (!publicRoute && !session?.user && !loading && !error) return <Navigate replace to={'/login?next=' + encodeURIComponent(pathname)} />;
  if (!publicRoute && session?.user && !session.user.emailVerified) return <Navigate replace to="/verify-email" />;
  return <div className="wrap coaching-page equipment-page">
    {publicRoute ? reference ? <Detail key={reference} reference={reference} /> : <Catalogue />
      : loading ? <p role="status">Checking equipment access…</p>
        : session?.user && (staff ? staffEquipment(session.user) : isCustomer(session.user))
          ? staff ? <Suspense fallback={<p role="status">Loading inventory…</p>}><Staff csrf={session.csrfToken} /></Suspense>
            : <MyEquipment csrf={session.csrfToken} />
          : <p role="alert">{error || 'Your account does not have equipment workspace access.'}</p>}
  </div>;
}
