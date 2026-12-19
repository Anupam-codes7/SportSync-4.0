import { useCallback, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { getVenues } from '../facilities/data';
import { BenefitList } from '../memberships/Benefits';
import { getMembershipDetail, membershipUrl, priceFor, venueLabel } from '../memberships/data';
import { BillingToggle, MembershipPrice } from '../memberships/Pricing';
import { checkoutPath, getOrder, getOrders, getPayments, methods, orderApi, orderPath, orderRef,
  type Order, type Payment } from './api';
import { VerifiedOrderReceipt } from './FinancialDocuments';
import { RefundSection } from './Refunds';
import { ActionFeedback, CommerceGate, LoadError, Status, Total, localStamp, money, paise, stamp, useCommerceAction } from './ui';

export function Checkout() { return <CommerceGate>{() => <CheckoutContent />}</CommerceGate>; }

function CheckoutContent() {
  const { slug = '' } = useParams();
  const [query] = useSearchParams();
  const navigate = useNavigate();
  const interval = query.get('billing') === 'annual' ? 'annual' : 'monthly';
  const venue = query.get('venue') ?? '';
  const [revision, setRevision] = useState(0);
  const load = useCallback((_key: string, signal: AbortSignal) => getMembershipDetail(JSON.stringify([slug, venue]), signal), [slug, venue]);
  const { result } = useRequest(JSON.stringify([slug, venue, revision]), load);
  const venues = useRequest('0', getVenues).result;
  const action = useCommerceAction();
  const plan = result.state === 'ready' ? result.value : null;
  const price = plan && priceFor(plan, interval);
  return <div className="wrap commerce-page">
    <Link to={membershipUrl(slug, interval, venue)}>Back to plan</Link>
    <header className="commerce-heading"><p className="eyebrow">Memberships</p><h1>Review membership</h1></header>
    {result.state === 'loading' && <p role="status">Loading the current plan…</p>}
    {result.state === 'error' && <LoadError message={result.message} refresh={() => setRevision(revision + 1)} />}
    {result.state === 'ready' && !plan && <p>This plan or venue is no longer available. <Link to="/memberships">Compare published plans</Link></p>}
    {plan && <div className="commerce-grid">
      <section className="commerce-panel"><h2>{plan.name}</h2><p>{plan.description}</p>
        <p>{venueLabel(plan)} · Published version {plan.version}</p><BenefitList benefits={plan.benefits} /></section>
      <section className="commerce-panel commerce-summary"><h2>Order summary</h2>
        <BillingToggle interval={interval} change={(choice) => navigate(checkoutPath(slug, choice, venue))} />
        {plan.scope.type === 'global' && venues.state === 'ready' && venues.value.entries.length > 0 && <label>Order venue
          <select value={venue} disabled={action.pending} onChange={(event) => navigate(checkoutPath(slug, interval, event.target.value))}>
            <option value="">Global order (platform review)</option>
            {!venues.value.entries.some((entry) => entry.slug === venue) && venue && <option value={venue}>{venue}</option>}
            {venues.value.entries.map((entry) => <option value={entry.slug} key={entry.slug}>{entry.name}</option>)}
          </select>
        </label>}
        <MembershipPrice plan={plan} interval={interval} />
        {plan.isSynthetic && <p>Synthetic demonstration · no money moves.</p>}
        {price && plan.availability.checkoutEnabled ? <button className="button" disabled={action.pending} onClick={() => void action.run(async () => {
          const { order } = await action.send<{ order: Order }>('orders/', { planSlug: plan.slug,
            planVersion: plan.version, interval, ...(venue && { venueSlug: venue }) }, { persistent: true });
          if (!orderRef.test(order?.reference)) throw new Error('Check your orders for the latest status.');
          navigate(orderPath(order.reference), { replace: true });
        })}>{action.pending ? 'Creating order…' : 'Create pending order'}</button> :
          <p>{price ? 'Checkout is unavailable for this offer.' : 'Choose a published billing interval.'}</p>}
        <ActionFeedback action={action} />
        {action.error && <button className="button button--ghost" onClick={() => setRevision(revision + 1)}>Refresh offer</button>}
        <Link to="/account/orders">View my orders</Link>
      </section>
    </div>}
  </div>;
}

export function CustomerOrders() { return <CommerceGate>{(user) => <OrderList key={user.id} />}</CommerceGate>; }

export function OrderList({ staff = false, venue = '' }: { staff?: boolean; venue?: string }) {
  const [revision, setRevision] = useState(0);
  const [filter, setFilter] = useState('');
  const [search, setSearch] = useState('');
  const path = staff ? 'sales/orders/' + (venue ? '?venue=' + encodeURIComponent(venue) : '') : 'orders/';
  const load = useCallback((_key: string, signal: AbortSignal) => getOrders(path, signal), [path]);
  const { result } = useRequest(path + ':' + revision, load);
  const items = result.state === 'ready' ? result.value.orders.filter((order) => (!filter || order.status === filter) &&
    [order.reference, order.plan.name, ...(staff ? [order.customer.email] : [])].some((field) => field.toLowerCase().includes(search.trim().toLowerCase()))) : [];
  return <section className={staff ? 'commerce-panel' : 'wrap commerce-page'}>
    {staff ? <h2>Orders</h2> : <h1>My membership orders</h1>}
    <div className="commerce-controls"><label>Search loaded orders<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      <label>Order status<select value={filter} onChange={(event) => setFilter(event.target.value)}><option value="">All statuses</option>
        <option value="pending_payment">Pending payment</option><option value="paid">Paid</option><option value="cancelled">Cancelled</option><option value="expired">Expired</option>
      </select></label><button className="button button--ghost" onClick={() => setRevision(revision + 1)}>Refresh orders</button></div>
    {result.state === 'loading' && <p role="status">Loading orders…</p>}
    {result.state === 'error' && <LoadError message={result.message} refresh={() => setRevision(revision + 1)} />}
    {result.state === 'ready' && <>
      {items.length === 0 && <p>{search || filter ? 'No loaded orders match.' : 'No membership orders yet.'}</p>}
      {items.length > 0 && (staff ? <div className="commerce-table-scroll" role="region" aria-label="Staff order results" tabIndex={0}>
        <table><caption className="sr-only">Venue commerce orders</caption><thead><tr><th scope="col">Order</th><th scope="col">Customer</th>
          <th scope="col">Status</th><th scope="col">Total</th></tr></thead><tbody>{items.map((order) => <tr key={order.reference}>
          <th scope="row"><OrderLink order={order} staff /><p>{stamp(order.createdAt)}</p></th><td>{order.customer.email}</td>
          <td><Status value={order.status} /></td><td><Total amount={order.totalAmountMinor} interval={order.interval} /></td>
        </tr>)}</tbody></table>
      </div> : <ul className="commerce-list">{items.map((order) => <li key={order.reference}>
        <div><OrderLink order={order} /><p>{stamp(order.createdAt)}</p><Status value={order.status} /></div>
        <Total amount={order.totalAmountMinor} interval={order.interval} />
      </li>)}</ul>)}
      {result.value.orders.length === 50 && <p>Showing the 50 most recent orders.</p>}
    </>}
    {!staff && <Link to="/memberships">Explore memberships</Link>}
  </section>;
}

function OrderLink({ order, staff = false }: { order: Order; staff?: boolean }) {
  return <Link to={orderPath(order.reference, staff)}>{order.plan.name} <span className="commerce-reference">{order.reference}</span></Link>;
}

export function OrderRoute({ staff = false }: { staff?: boolean }) {
  const { reference = '' } = useParams();
  return <CommerceGate staff={staff}>{(user) => <OrderDetail key={user.id + ':' + reference} reference={reference} staff={staff} />}</CommerceGate>;
}

function OrderDetail({ reference, staff }: { reference: string; staff: boolean }) {
  const [revision, setRevision] = useState(0);
  const [paymentOffset, setPaymentOffset] = useState(0);
  const refresh = () => { setPaymentOffset(0); setRevision(revision + 1); };
  const base = orderApi(reference, staff);
  const load = useCallback(async (_key: string, signal: AbortSignal) => {
    if (!orderRef.test(reference)) throw new Error('Order unavailable.');
    return getOrder(reference, staff, signal);
  }, [reference, staff]);
  const { result, previous } = useRequest(String(revision), load);
  const order = result.state === 'ready' ? result.value.order : result.state === 'loading' ? previous?.order : null;
  const loadPayments = useCallback(async (_key: string, signal: AbortSignal) =>
    orderRef.test(reference) ? getPayments(`${base}payments/?offset=${paymentOffset}`, signal) : null, [base, paymentOffset, reference]);
  const payments = useRequest(`${revision}:${paymentOffset}`, loadPayments).result;
  const cancel = useCommerceAction();
  return <div className="wrap commerce-page">
    <Link to={staff ? '/commerce?tab=orders' : '/account/orders'}>{staff ? 'Commerce workspace' : 'Back to my orders'}</Link>
    <header className="commerce-heading"><h1>Membership order</h1><p className="commerce-reference">{reference}</p></header>
    {result.state === 'loading' && <p role="status">Loading order…</p>}
    {result.state === 'error' && <LoadError message={result.message} refresh={refresh} />}
    {order && <>
      <div className="commerce-grid"><section className="commerce-panel"><Status value={order.status} /><h2>{order.plan.name}</h2>
        <p>Version {order.plan.version} · {order.planScope.venue?.name ?? 'All published venues'}</p>
        {order.originatingVenue && <p>Order venue {order.originatingVenue.name}</p>}
        {staff && <p>{order.customer.email}</p>}
        {order.termsSnapshot.isSynthetic && <p>Synthetic demonstration · no money moves.</p>}
        <BenefitList benefits={order.termsSnapshot.benefits} />
      </section><section className="commerce-panel commerce-summary"><h2>Order total</h2>
        <Total amount={order.totalAmountMinor} interval={order.interval} />
        <ol className="commerce-timeline"><li>Created {stamp(order.createdAt)}</li><li>Expiry deadline {stamp(order.expiresAt)}</li>
          {order.paidAt && <li>Payment verified {stamp(order.paidAt)}</li>}
          {order.cancelledAt && <li>Cancelled {stamp(order.cancelledAt)} {order.cancellationReason}</li>}
        </ol>
        <button className="button button--ghost" onClick={refresh}>Refresh status</button>
        {order.status === 'pending_payment' && !staff && <details><summary>Cancel this order</summary>
          <p>Cancellation is final. A submitted claim remains available for reconciliation.</p>
          <button className="button button--ghost" disabled={cancel.pending || result.state !== 'ready'} onClick={() => void cancel.run(async () => {
            await cancel.send(base + 'cancel/', {}); refresh();
          })}>Confirm cancellation</button><ActionFeedback action={cancel} />
        </details>}
        {order.status === 'paid' && <><Link to={orderPath(order.reference, staff) + '/documents'}>View invoice and receipt</Link>
          {!staff && <Link to="/account?section=memberships">Membership dashboard and Digital Athlete Pass</Link>}</>}
      </section></div>
      {order.status === 'paid' && order.paidAt && !staff && <VerifiedOrderReceipt reference={order.reference} />}
      <section className="commerce-panel"><h2>Payment history</h2>
        {payments.state === 'loading' && <p role="status">Loading payments…</p>}
        {payments.state === 'error' && <LoadError message={payments.message} refresh={refresh} />}
        {payments.state === 'ready' && payments.value && <>
          {order.status === 'pending_payment' && !staff && <p>
            {payments.value.payments.some((payment) => payment.status === 'submitted')
              ? 'A submitted claim is awaiting independent verification. Check this page for the result before submitting the same payment again.'
              : order.termsSnapshot.isSynthetic ? 'No verified payment is linked to this order. You can record a demonstration claim below.'
                : 'No online payment is available for this order.'}
          </p>}
          {payments.value.payments.length ? <ul className="commerce-list">{payments.value.payments.map((item) => <li key={item.reference}>
            <PaymentFacts payment={item} />{staff && <Link to={'/commerce/payments/' + item.reference}>Payment details</Link>}</li>)}</ul> : <p>No payment claims recorded.</p>}
          <div className="commerce-controls">{paymentOffset > 0 && <button className="button button--ghost" onClick={() => setPaymentOffset(Math.max(0, paymentOffset - 25))}>Previous payments</button>}
            {payments.value.nextOffset !== null && <button className="button button--ghost" onClick={() => setPaymentOffset(payments.value?.nextOffset ?? 0)}>Next payments</button>}</div>
        </>}
      </section>
      {order.termsSnapshot.isSynthetic && (staff || order.status === 'pending_payment') &&
        <PaymentForm order={order} staff={staff} refresh={refresh} refreshing={result.state !== 'ready'} />}
      {order.termsSnapshot.isSynthetic && <RefundSection order={order} staff={staff} />}
    </>}
  </div>;
}

export function PaymentFacts({ payment, detail = false }: { payment: Payment; detail?: boolean }) {
  return <div className="commerce-payment-facts"><Status value={payment.status} />
    <p>{methods[payment.method]} · Recorded amount {money(payment.amountMinor)}</p>
    <p className="commerce-reference">{payment.reference}</p><p>Submitted {stamp(payment.createdAt)}</p>
    {detail && payment.recordedBy && <p>Recorded by {payment.recordedBy.name || `Account ${payment.recordedBy.id}`}</p>}
    {payment.maskedExternalReference && <p>Transaction ending {payment.maskedExternalReference}</p>}
    {payment.claimedPaidAt && <p>Claimed payment time {stamp(payment.claimedPaidAt)}</p>}
    {payment.reviewedAt && <p>Reviewed {stamp(payment.reviewedAt)}</p>}
    {payment.receivedAt && <p>Funds confirmed at {stamp(payment.receivedAt)} · {money(payment.receivedAmountMinor ?? -1)}</p>}
    {payment.maskedEvidenceReference && detail && <p>Reconciliation record {payment.maskedEvidenceReference}</p>}
    {payment.outcomeReason && <p>Review outcome {payment.outcomeReason.replaceAll('_', ' ')}</p>}
  </div>;
}

function PaymentForm({ order, staff, refresh, refreshing }: { order: Order; staff: boolean; refresh: () => void; refreshing: boolean }) {
  const [method, setMethod] = useState<keyof typeof methods>(staff ? 'cash' : 'offline_upi');
  const action = useCommerceAction();
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    void action.run(async () => {
      const { payment } = await action.send<{ payment: Payment }>(orderApi(order.reference, staff) + 'payments/', {
        method, amountMinor: paise(data.get('amount')), ...(method !== 'cash' && { externalReference: String(data.get('reference')).trim() }),
        ...(data.get('claimedAt') && { claimedPaidAt: localStamp(data.get('claimedAt')) }),
      });
      form.reset();
      action.setMessage(`Payment claim ${payment.reference} recorded. An independent reviewer must confirm funds before activation.`);
      refresh();
    });
  }
  return <section className="commerce-panel"><h2>{staff ? 'Record offline payment' : 'Submit a payment claim'}</h2>
    <p>Use synthetic references and amounts only. A claim requires independent verification before membership can activate.</p>
    <form className="commerce-form" onSubmit={submit}><fieldset disabled={action.pending || refreshing}>
      <label>Payment method<select value={method} onChange={(event) => setMethod(event.target.value as keyof typeof methods)}>
        {Object.entries(methods).filter(([key]) => staff || key === 'offline_upi' || key === 'bank_transfer')
          .map(([key, title]) => <option key={key} value={key}>{title}</option>)}
      </select></label>
      <label>Recorded amount in INR<input name="amount" inputMode="decimal" required maxLength={17} /></label>
      {method !== 'cash' && <label>Transaction reference<input name="reference" autoComplete="off" required maxLength={80} /></label>}
      <label>Claimed payment time (optional, device time zone)<input name="claimedAt" step="1" type="datetime-local" /></label>
      <button className="button">{staff ? 'Record payment claim' : 'Submit payment claim'}</button>
    </fieldset></form><ActionFeedback action={action} />
  </section>;
}
