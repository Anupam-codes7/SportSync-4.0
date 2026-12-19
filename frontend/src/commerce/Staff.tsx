import { useCallback, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { getVenues } from '../facilities/data';
import type { User } from '../identity/api';
import { getMembershipPlans, priceFor, type BillingInterval } from '../memberships/data';
import { commerce, getLeads, getOrder, getPayments, hasCommerceRole, leadRef, orderPath, paymentRef,
  type Contact, type Lead, type Order } from './api';
import { OrderList, PaymentFacts } from './Customer';
import { FinancialCaseQueue } from './Refunds';
import { ActionFeedback, CommerceGate, LoadError, Status, Total, localStamp, paise, useCommerceAction } from './ui';

const creators = ['sales_executive', 'admin'];
const leadStates = ['new', 'contacted', 'qualified', 'order_initiated', 'closed_lost'];
const leadLabels = ['New', 'Contacted', 'Qualified', 'Order initiated', 'Closed lost'];

export function StaffWorkspace() { return <CommerceGate staff>{(user) => <Workspace key={user.id} user={user} />}</CommerceGate>; }

function Workspace({ user }: { user: User }) {
  const [query, setQuery] = useSearchParams();
  const view = query.get('tab');
  const canReview = hasCommerceRole(user, ['admin']);
  const tab = view === 'orders' || view === 'refunds' || view === 'reconciliation' || view === 'payments' && canReview ? view : 'leads';
  const granted = [...new Set(user.venueRoles.filter((role) => ['admin', 'receptionist', 'sales_executive'].includes(role.role)).map((role) => role.venueSlug))];
  const load = useCallback(async (_: string, signal: AbortSignal) => user.isPlatformSuperadmin ? (await getVenues('0', signal)).entries : [], [user.isPlatformSuperadmin]);
  const venues = useRequest(String(user.id), load).result;
  const available = user.isPlatformSuperadmin ? (venues.state === 'ready' ? venues.value : []) : granted.map((slug) => ({ slug, name: slug }));
  const selected = query.get('venue');
  const venue = available.some((item) => item.slug === selected) ? selected ?? '' : available[0]?.slug ?? '';
  function href(next: string) { return '/commerce?' + new URLSearchParams({ tab: next, ...(venue && { venue }) }); }
  return <div className="wrap commerce-page">
    <header className="commerce-heading"><p className="eyebrow">Venue operations</p><h1>Membership commerce</h1><p>Synthetic workflows for local development.</p></header>
    <nav className="commerce-nav" aria-label="Commerce workspace">
      <Link aria-current={tab === 'leads' ? 'page' : undefined} to={href('leads')}>Leads</Link>
      <Link aria-current={tab === 'orders' ? 'page' : undefined} to={href('orders')}>Orders and reception</Link>
      {canReview && <Link aria-current={tab === 'payments' ? 'page' : undefined} to={href('payments')}>Payment review</Link>}
      <Link aria-current={tab === 'refunds' ? 'page' : undefined} to={href('refunds')}>Refunds</Link>
      <Link aria-current={tab === 'reconciliation' ? 'page' : undefined} to={href('reconciliation')}>Reconciliation</Link>
    </nav>
    {available.length > 0 && (tab === 'orders' || tab === 'leads') && <label className="commerce-venue">Working venue<select value={venue} onChange={(event) => setQuery({ tab, venue: event.target.value })}>
      {available.map((item) => <option key={item.slug} value={item.slug}>{item.name}</option>)}
    </select></label>}
    {tab === 'leads' && <Leads key={venue} venue={venue} />}
    {tab === 'orders' && <><OrderList key={venue} staff venue={venue} />
      {user.isPlatformSuperadmin && venue && <details className="commerce-panel"><summary>All authorized orders, including global orders</summary><OrderList staff /></details>}
      {venue && <CustomerAssistance key={venue} venue={venue} user={user} />}</>}
    {tab === 'payments' && <PaymentQueue />}
    {(tab === 'refunds' || tab === 'reconciliation') && <FinancialCaseQueue key={tab} reconciliation={tab === 'reconciliation'} />}
  </div>;
}

function Leads({ venue }: { venue: string }) {
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const path = 'sales/leads/' + (venue ? '?venue=' + encodeURIComponent(venue) : '');
  const { result, retry } = useRequest(path, getLeads);
  const entries = result.state === 'ready' ? result.value.leads.filter((lead) => (!status || lead.status === status) &&
    [lead.reference, lead.customer?.email, lead.prospect.email, lead.prospect.name].some((value) => value?.toLowerCase().includes(search.trim().toLowerCase()))) : [];
  return <section className="commerce-panel"><h2>Membership leads</h2>
    <div className="commerce-controls"><label>Search loaded leads<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      <label>Lead status<select value={status} onChange={(event) => setStatus(event.target.value)}><option value="">All statuses</option>
        {leadStates.map((value, index) => <option key={value} value={value}>{leadLabels[index]}</option>)}<option value="converted">Converted</option>
      </select></label></div>
    {result.state === 'loading' && <p role="status">Loading leads…</p>}
    {result.state === 'error' && <LoadError message={result.message} refresh={retry} />}
    {result.state === 'ready' && (entries.length ? <ul className="commerce-list">{entries.map((lead) => <li key={lead.reference}>
      <div><Link to={'/commerce/leads/' + lead.reference}>{lead.customer?.email || lead.prospect.name}</Link>
        <p className="commerce-reference">{lead.reference}</p><p>{lead.venue.name}</p></div><Status value={lead.status} />
    </li>)}</ul> : <p>No loaded leads match.</p>)}
  </section>;
}

export function LeadRoute() {
  const { reference = '' } = useParams();
  return <CommerceGate staff>{(user) => <LeadDetail key={user.id + reference} reference={reference} user={user} />}</CommerceGate>;
}

function LeadDetail({ reference, user }: { reference: string; user: User }) {
  const [revision, setRevision] = useState(0);
  const path = `sales/leads/${reference}/`;
  const load = useCallback(async (_key: string, signal: AbortSignal) => {
    if (!leadRef.test(reference)) throw new Error('Membership lead unavailable.');
    return commerce<{ lead: Lead }>(path, { signal });
  }, [path, reference]);
  const { result, retry } = useRequest(String(revision), load);
  const action = useCommerceAction();
  const lead = result.state === 'ready' ? result.value.lead : null;
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void action.run(async () => {
      await action.send(path, { status: form.get('status'), notes: form.get('notes') }, { method: 'PATCH' });
      action.setMessage('Lead updated.'); setRevision(revision + 1);
    });
  }
  return <div className="wrap commerce-page"><Link to="/commerce">Back to leads</Link><h1>Membership lead</h1>
    {result.state === 'loading' && <p role="status">Loading lead…</p>}
    {result.state === 'error' && <LoadError message={result.message} refresh={retry} />}
    {lead && <><section className="commerce-panel"><h2>{lead.customer?.email ?? lead.prospect.name}</h2>
      <p>{lead.venue.name}</p><p className="commerce-reference">{lead.reference}</p><Status value={lead.status} />
      {!lead.customer && <p>{lead.prospect.email} {lead.prospect.phone}</p>}
      {lead.interestedPlanSlug && <p>Plan interest {lead.interestedPlanSlug} · {lead.preferredInterval ?? 'Billing undecided'}</p>}
      {lead.status === 'converted' ? <p>Converted through verified payment.</p> :
        <form onSubmit={submit} className="commerce-form"><fieldset disabled={action.pending}>
          <label>Lead status<select name="status" defaultValue={lead.status}>{leadStates.map((value, index) =>
            <option key={value} value={value}>{leadLabels[index]}</option>)}</select></label>
          <label>Notes<textarea name="notes" defaultValue={lead.notes} maxLength={2000} /></label>
          <button className="button">Save lead update</button>
        </fieldset></form>}
      <ActionFeedback action={action} />
    </section>
    {lead.status !== 'converted' && lead.status !== 'closed_lost' && <CustomerAssistance key={lead.reference} user={user} venue={lead.venue.slug} lead={lead} />}</>}
  </div>;
}

function CustomerAssistance({ user, venue, lead }: { user: User; venue: string; lead?: Lead }) {
  const [customer, setCustomer] = useState<Contact | null>(lead?.customer ?? null);
  const [planSlug, setPlanSlug] = useState(lead?.interestedPlanSlug ?? '');
  const [interval, setInterval] = useState<BillingInterval>(lead?.preferredInterval ?? 'monthly');
  const lookup = useCommerceAction();
  const create = useCommerceAction();
  const navigate = useNavigate();
  const allowed = hasCommerceRole(user, creators, venue);
  const load = useCallback((_key: string, signal: AbortSignal) => allowed ? getMembershipPlans(venue, signal) : Promise.resolve([]), [venue, allowed]);
  const { result, retry } = useRequest(venue, load);
  const plans = result.state === 'ready' ? result.value?.filter((plan) => plan.availability.checkoutEnabled) ?? [] : [];
  const plan = plans.find((item) => item.slug === planSlug);
  const price = plan && priceFor(plan, interval);
  function find(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const email = new FormData(event.currentTarget).get('email');
    setCustomer(null);
    void lookup.run(async () => { setCustomer((await lookup.send<{ customer: Contact }>('sales/customers/lookup/', { email, venueSlug: venue })).customer); });
  }
  return <section className="commerce-panel"><h2>Customer assistance</h2>
    {!lead?.customer && <form className="commerce-form" onSubmit={find}>
      <label>Exact customer email<input name="email" type="email" autoComplete="off" required maxLength={254} /></label>
      <button className="button button--ghost" disabled={lookup.pending}>Find customer for this venue</button>
    </form>}
    <ActionFeedback action={lookup} />
    {customer && <p role="status">Customer {customer.name} {customer.email}</p>}
    {!allowed && <p>Reception can <Link to="/memberships">review published plans</Link>, find orders and record payment claims. Ask Sales or a venue administrator to create the order.</p>}
    {allowed && result.state === 'error' && <LoadError message={result.message} refresh={retry} />}
    {allowed && result.state === 'loading' && <p role="status">Loading available plans…</p>}
    {allowed && result.state === 'ready' && (!plans.length ? <p>No checkout-enabled plans for this venue.</p> :
      <form className="commerce-form" onSubmit={(event) => {
        event.preventDefault();
        if (!customer || !plan || !price) return;
        void create.run(async () => {
          const { order } = await create.send<{ order: Order }>('sales/orders/', {
            customerId: customer.id, venueSlug: venue, planSlug: plan.slug, planVersion: plan.version, interval,
            ...(lead && { leadReference: lead.reference }),
          });
          navigate(orderPath(order.reference, true));
        });
      }}><fieldset disabled={create.pending}>
        <label>Membership plan<select value={planSlug} onChange={(event) => setPlanSlug(event.target.value)}>
          <option value="">Choose a plan</option>{plans.map((item) => <option key={item.slug} value={item.slug}>{item.name}</option>)}
        </select></label>
        <label>Billing period<select value={interval} onChange={(event) => setInterval(event.target.value as BillingInterval)}>
          <option value="monthly">Monthly</option><option value="annual">Annual</option></select></label>
        {price && <Total amount={price.amountMinor} interval={interval} />}
        <button className="button" disabled={!customer || !price}>Create staff-assisted order</button>
      </fieldset></form>)}
    <ActionFeedback action={create} />
  </section>;
}

function PaymentQueue() {
  const [status, setStatus] = useState('submitted');
  const [search, setSearch] = useState('');
  const [reference, setReference] = useState('');
  const [offset, setOffset] = useState(0);
  const path = 'sales/payments/?' + new URLSearchParams({ status, offset: String(offset), ...(reference && { reference }) });
  const { result, retry } = useRequest(path, getPayments);
  return <section className="commerce-panel"><h2>Payment review queue</h2>
    <form className="commerce-controls" onSubmit={(event) => { event.preventDefault(); setOffset(0); setReference(search.trim()); }}>
      <label>Payment or order reference<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      <label>Payment status<select value={status} onChange={(event) => { setOffset(0); setStatus(event.target.value); }}>
        <option value="submitted">Awaiting verification</option><option value="verified">Verified</option>
        <option value="unreconciled">Reconciliation required</option><option value="rejected">Rejected</option><option value="">All statuses</option>
      </select></label><button className="button button--ghost">Search payments</button>
    </form>
    {result.state === 'loading' && <p role="status">Loading payment queue…</p>}
    {result.state === 'error' && <LoadError message={result.message} refresh={retry} />}
    {result.state === 'ready' && <>
      {result.value.payments.length ? <ul className="commerce-list">{result.value.payments.map((payment) => <li key={payment.reference}>
        <PaymentFacts payment={payment} /><div><p>{payment.venueSlug ?? 'Global'} · {payment.orderReference}</p>
          <Link to={'/commerce/payments/' + payment.reference}>Review {payment.reference}</Link></div>
      </li>)}</ul> : <p>No matching payments.</p>}
      <div className="commerce-controls">{offset > 0 && <button className="button button--ghost" onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</button>}
        {result.value.nextOffset !== null && <button className="button button--ghost" onClick={() => setOffset(result.value.nextOffset ?? 0)}>Next</button>}</div>
    </>}
  </section>;
}

export function ReviewRoute() {
  const { reference = '' } = useParams();
  return <CommerceGate staff>{(user) => <Review key={user.id + reference} reference={reference} user={user} />}</CommerceGate>;
}

function Review({ reference, user }: { reference: string; user: User }) {
  const [revision, setRevision] = useState(0);
  const load = useCallback(async (_key: string, signal: AbortSignal) => {
    if (!paymentRef.test(reference)) return null;
    const { payments } = await getPayments('sales/payments/?reference=' + reference, signal);
    const payment = payments.find((entry) => entry.reference === reference);
    return payment ? { payment, order: (await getOrder(payment.orderReference, true, signal)).order } : null;
  }, [reference]);
  const { result } = useRequest(String(revision), load);
  const review = useCommerceAction();
  const pair = result.state === 'ready' ? result.value : null;
  function decide(event: FormEvent<HTMLFormElement>, kind: 'verify' | 'reject') {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    void review.run(async () => {
      const body = kind === 'verify' ? { receivedAmountMinor: paise(fields.get('amount')),
        receivedAt: localStamp(fields.get('receivedAt')), evidenceReference: String(fields.get('evidenceReference')).trim() }
        : { reason: fields.get('reason'), confirmedInvalid: fields.get('confirmed') === 'on' };
      const { payment } = await review.send<{ payment: { status: string } }>(`sales/payments/${reference}/${kind}/`, body);
      review.setMessage(payment.status === 'unreconciled' ? 'Received funds retained for manual reconciliation.' :
        payment.status === 'verified' ? 'Payment verified and membership activated.' : 'Invalid payment claim rejected.');
      setRevision(revision + 1);
    });
  }
  return <div className="wrap commerce-page"><Link to="/commerce?tab=payments">Commerce workspace</Link><h1>Offline payment review</h1>
    {result.state === 'loading' && <p role="status">Loading payment and order…</p>}
    {result.state === 'error' && <LoadError message={result.message} refresh={() => setRevision(revision + 1)} />}
    {result.state === 'ready' && !pair && <p>Payment unavailable.</p>}
    {pair && <>
      <div className="commerce-grid"><section className="commerce-panel"><h2>Submitted claim</h2><PaymentFacts payment={pair.payment} detail /></section>
        <section className="commerce-panel"><h2>Expected payment</h2><Total amount={pair.order.totalAmountMinor} interval={pair.order.interval} />
          <p>{pair.order.plan.name} · {pair.order.customer.email}</p><Status value={pair.order.status} />
          <Link to={orderPath(pair.order.reference, true)}>Open order details</Link></section></div>
      {pair.payment.status === 'submitted' && hasCommerceRole(user, ['admin'], pair.payment.venueSlug ?? null) &&
        pair.payment.recordedBy && pair.payment.recordedBy.id !== user.id && pair.order.customer.id !== user.id && pair.order.termsSnapshot.isSynthetic &&
        <section className="commerce-panel"><h2>Independent reconciliation</h2>
          <p>Confirm against the independent synthetic reconciliation record. A cancelled or expired order or an amount mismatch will retain evidence for manual reconciliation.</p>
          <form className="commerce-form" onSubmit={(event) => decide(event, 'verify')}><fieldset disabled={review.pending}>
            <label>Confirmed amount in INR<input name="amount" required inputMode="decimal" maxLength={17} /></label>
            <label>Funds received at (device time zone)<input name="receivedAt" required step="1" type="datetime-local" /></label>
            <label>Reconciliation evidence reference<input name="evidenceReference" required maxLength={80} autoComplete="off" /></label>
            <label className="commerce-check"><input type="checkbox" required /> I independently confirmed the received funds.</label>
            <button className="button">Confirm received funds</button>
          </fieldset></form>
          <details><summary>Reject invalid claim</summary><form className="commerce-form" onSubmit={(event) => decide(event, 'reject')}>
            <fieldset disabled={review.pending}>
              <label>Reason<select name="reason"><option value="no_funds_received">No funds received</option>
                <option value="incorrect_reference">Incorrect reference</option><option value="duplicate_claim">Duplicate claim</option>
                <option value="incorrect_claim">Incorrect claim</option></select></label>
              <label className="commerce-check"><input type="checkbox" name="confirmed" required /> This claim is invalid and represents no received funds.</label>
              <button className="button button--ghost">Confirm rejection</button>
            </fieldset></form></details>
        </section>}
      {pair.payment.status === 'submitted' && (pair.payment.recordedBy?.id === user.id || pair.order.customer.id === user.id) &&
        <p>A separate authorized reviewer must decide this claim.</p>}
    </>}
    <ActionFeedback action={review} />
    {review.error && <button className="button button--ghost" onClick={() => setRevision(revision + 1)}>Refresh payment status</button>}
  </div>;
}
