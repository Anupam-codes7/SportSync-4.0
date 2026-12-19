import { useState, type FormEvent, type ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';
import { PublicRequestError, useRequest } from '../catalogue/useRequest';
import { Brand } from '../components/Brand';
import { commerce, methods, orderApi, orderPath, type Order } from './api';
import { ActionFeedback, CommerceGate, LoadError, localStamp, money, paise, stamp, useCommerceAction } from './ui';
import './financial-documents.css';

const reasons: Record<string, string> = {
  purchase_error: 'Purchase error', duplicate_payment: 'Duplicate payment', service_not_provided: 'Service not provided',
  activation_failure: 'Failed activation', overpayment: 'Overpayment', underpayment: 'Underpayment',
  late_payment: 'Late received funds', terminal_order_payment: 'Expired or cancelled order payment',
};
const statuses: Record<string, string> = {
  requested: 'Refund requested', approved: 'Approved · amount reserved', rejected: 'Rejected', withdrawn: 'Withdrawn',
  verified: 'Independently verified', recorded: 'Awaiting independent verification', invalid: 'Invalid', disputed: 'Disputed',
  open: 'Open', under_review: 'Under review', resolved: 'Resolved', received_funds: 'Unallocated received funds',
  duplicate_claim: 'Duplicate claim', return_exception: 'Returned-funds exception',
};
type Evidence = { reference: string; method: keyof typeof methods; amountMinor: number; returnedAt: string; status: string;
  maskedReference: string; maskedDestination: string; destinationKind: string; recordedBy: string; canReview: boolean; canResolve: boolean };
type Refund = { reference: string; orderReference: string; paymentReference: string; decision: string; reason: string;
  requestedAt: string; decidedAt: string | null; approvedAmountMinor: number; returnedAmountMinor: number; returnedAt: string | null;
  resolutionPending: boolean; finalizedAt: string | null; adjustmentReference: string | null; canWithdraw: boolean;
  underReconciliation: boolean; payoutStarted: boolean; venue?: string; eligibilityType?: string; expectedAmountMinor?: number;
  maskedSupport?: string; evidence?: Evidence[]; canDecide?: boolean; canRecord?: boolean; canStart?: boolean;
  canRelease?: boolean; canFinalize?: boolean; canAudit?: boolean };
type Reconciliation = { reference: string; orderReference: string; kind: string; status: string; openedAt: string;
  outcome: string; paymentReference: string | null; refundReference: string | null; reason: string | null;
  maskedReference: string; confirmedReceivedMinor: number | null; canReview: boolean };
type ReturnDocument = { reference: string; issuedAt: string; snapshot: {
  synthetic: boolean; notice: string; type: string; currency: string; amountMinor: number; orderReference: string;
  paymentReference: string; refundReference: string; returnReference: string; originalInvoiceReference: string | null;
  verifiedAt: string; maskedExternalReference: string; method: keyof typeof methods;
  invoiceSnapshot?: { plan: { name: string; version: number }; interval: string; taxTreatment: string; taxDisclosure: string;
    grossAmountMinor: number; baseAmountMinor: number; taxAmountMinor: number; taxComponents: { code: string; label: string; amountMinor: number }[] } } };
type Source = { paymentReference: string; reasons: string[] };
const refundLink = (reference: string) => '/commerce/refunds/' + reference;
const reconciliationLink = (reference: string) => '/commerce/reconciliations/' + reference;
const api = (reference: string, action = '') => `sales/refunds/${reference}/${action && action + '/'}`;

function read<T>(path: string, signal: AbortSignal) { return commerce<T>(path.split('|')[0], { signal }); }
async function readOrderRefunds(path: string, signal: AbortSignal) {
  const result = await read<{ refunds: Refund[]; eligibleSources: Source[] }>(path, signal);
  if (!Array.isArray(result.refunds) || !Array.isArray(result.eligibleSources)) {
    throw new PublicRequestError('Refund history could not be read.');
  }
  return result;
}
function Notice<T>({ result, retry }: { result: { state: 'loading' } | { state: 'ready'; value: T } | { state: 'error'; message: string }; retry: () => void }) {
  if (result.state === 'loading') return <p role="status">Loading financial cases…</p>;
  return result.state === 'error' ? <LoadError message={result.message} refresh={retry} /> : null;
}

export function RefundSection({ order, staff }: { order: Order; staff: boolean }) {
  const [revision, setRevision] = useState(0);
  const path = orderApi(order.reference, staff) + 'refunds/';
  const { result, retry } = useRequest(path + '|' + revision, readOrderRefunds);
  const action = useCommerceAction();
  const change = () => setRevision((value) => value + 1);
  return <section className="commerce-panel"><h2>Refunds and adjustments</h2>
    <Notice result={result} retry={retry} />
    {result.state === 'ready' && <>
      {result.value.refunds.length === 0 && <p>No refund requests for this order.</p>}
      <ul className="commerce-list">{result.value.refunds.map((item) => <li key={item.reference}>
        <RefundSummary data={item} staff={staff} />
        {staff && <Link to={refundLink(item.reference)}>Open refund case</Link>}
        {item.canWithdraw && <button className="button button--ghost" disabled={action.pending} onClick={() => void action.run(async () => {
          await action.send(`orders/refunds/${item.reference}/withdraw/`, {}); change();
        })}>Withdraw request</button>}
      </li>)}</ul>
      {result.value.eligibleSources.length > 0 && <RequestRefund key={revision} sources={result.value.eligibleSources} path={path} done={change} />}
    </>}
    <ActionFeedback action={action} />
  </section>;
}

function RequestRefund({ sources, path, done }: { sources: Source[]; path: string; done: () => void }) {
  const [payment, setPayment] = useState(sources[0].paymentReference);
  const action = useCommerceAction();
  return <details><summary>Request a refund</summary><form className="commerce-form" onSubmit={(event) => {
    event.preventDefault(); const fields = new FormData(event.currentTarget);
    void action.run(async () => {
      await action.send(path, { paymentReference: payment, reason: fields.get('reason'), supportReference: fields.get('support') });
      done();
    });
  }}><fieldset disabled={action.pending}>
    <p>Use a synthetic case reference. Staff will review eligibility and any returned funds separately.</p>
    <label>Source payment<select value={payment} onChange={(event) => setPayment(event.target.value)}>
      {sources.map((source) => <option key={source.paymentReference}>{source.paymentReference}</option>)}
    </select></label>
    <label>Refund reason<select key={payment} name="reason">{sources.find((source) => source.paymentReference === payment)?.reasons.map((reason) =>
      <option value={reason} key={reason}>{reasons[reason]}</option>)}</select></label>
    <ReferenceField name="support">Supporting record reference</ReferenceField>
    <Check>I confirm this request relates to the selected payment.</Check>
    <button className="button">Submit refund request</button>
  </fieldset></form><ActionFeedback action={action} /></details>;
}

function RefundSummary({ data, staff }: { data: Refund; staff: boolean }) {
  return <div className="commerce-payment-facts">
    <p className="commerce-reference">{data.reference}</p>
    <p>{reasons[data.reason]} · {statuses[data.decision]}</p>
    <p>Requested {stamp(data.requestedAt)}{data.decidedAt && <> · Decision {stamp(data.decidedAt)}</>}</p>
    {data.approvedAmountMinor > 0 && <p>{data.decision === 'withdrawn' ? 'Released' : 'Approved'} {money(data.approvedAmountMinor)}</p>}
    {data.payoutStarted && !data.returnedAmountMinor && <p>External return under review</p>}
    {data.returnedAmountMinor > 0 && <p>Independently verified return {money(data.returnedAmountMinor)}{data.returnedAt && <> · {stamp(data.returnedAt)}</>}</p>}
    {data.underReconciliation && <p>Reconciliation is pending.</p>}
    {data.resolutionPending && <p>Return evidence is confirmed. Finalizing financial and membership records.</p>}
    {data.finalizedAt && <p>Resolution completed {stamp(data.finalizedAt)}.</p>}
    {data.adjustmentReference && <Link to={orderPath(data.orderReference, staff) + '/adjustments/' + data.adjustmentReference}>View financial adjustment</Link>}
    {!staff && data.adjustmentReference && <Link to="/account?section=memberships">Membership and Athlete Pass status</Link>}
  </div>;
}

function ReferenceField({ name, children }: { name: string; children: ReactNode }) {
  return <label>{children}<input name={name} autoComplete="off" maxLength={80} required /></label>;
}
function Check({ name, children }: { name?: string; children: ReactNode }) {
  return <label className="commerce-check"><input type="checkbox" name={name} required />{children}</label>;
}

function CaseForm({ path, body, title, children, done }: { path: string; body: (form: FormData) => object; title: string;
  children?: ReactNode; done: () => void }) {
  const action = useCommerceAction();
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const fields = new FormData(event.currentTarget);
    void action.run(async () => { await action.send(path, body(fields)); done(); });
  }
  return <><form className="commerce-form" onSubmit={submit}><fieldset disabled={action.pending}>{children}
    <button className="button button--ghost">{title}</button></fieldset></form><ActionFeedback action={action} /></>;
}

export function RefundRoute() {
  const { reference = '' } = useParams();
  return <CommerceGate staff>{(user) => <StaffRefund key={user.id + reference} reference={reference} />}</CommerceGate>;
}

function StaffRefund({ reference }: { reference: string }) {
  const [revision, setRevision] = useState(0);
  const { result, retry } = useRequest(api(reference) + '|' + revision, read<{ refund: Refund }>);
  const data = result.state === 'ready' ? result.value.refund : null;
  const done = () => setRevision((value) => value + 1);
  return <div className="wrap commerce-page"><Link to="/commerce?tab=refunds">Back to refunds</Link><h1>Refund review</h1>
    <Notice result={result} retry={retry} />
    {data && <><section className="commerce-panel"><RefundSummary data={data} staff />
      <Link to={orderPath(data.orderReference, true)}>View source order</Link>
      {data.expectedAmountMinor !== undefined && <p>Confirmed source amount {money(data.expectedAmountMinor)}</p>}
      <p>Supporting reference {data.maskedSupport}</p><p>Eligibility evidence type {data.eligibilityType?.replaceAll('_', ' ')}</p>
    </section>
    {data.canDecide && <section className="commerce-panel"><h2>Eligibility decision</h2>
      <CaseForm path={api(reference, 'approve')} title="Approve and reserve amount" done={done} body={(form) => ({
        eligibilityReference: form.get('eligibility'), evidenceType: data.eligibilityType, confirmedEligible: form.has('confirmed'),
      })}><ReferenceField name="eligibility">Independent eligibility evidence reference</ReferenceField>
        <Check name="confirmed">I reviewed the case-specific evidence and confirm eligibility.</Check></CaseForm>
      <details><summary>Reject request</summary><CaseForm path={api(reference, 'reject')} title="Reject refund request" done={done}
        body={(form) => ({ eligibilityReference: form.get('eligibility') })}>
        <ReferenceField name="eligibility">Rejection evidence reference</ReferenceField>
      </CaseForm></details>
    </section>}
    {data.canRecord && <section className="commerce-panel"><h2>External return evidence</h2>
      <p>Synthetic records only. Mark payout work before recording the return. Use independent references without bank or card details.</p>
      {data.canStart && <CaseForm path={api(reference, 'start')} title="Mark payout work started" done={done} body={() => ({})} />}
      <details><summary>Record a return attempt</summary><CaseForm path={api(reference, 'record')} title="Record return evidence" done={done} body={(form) => ({
        method: form.get('method'), amountMinor: paise(form.get('amount')), returnedAt: localStamp(form.get('returnedAt')),
        returnReference: form.get('external'), destinationKind: form.get('destination'), destinationReference: form.get('destinationProof'),
      })}><label>Method<select name="method">{Object.entries(methods).map(([value, label]) =>
        <option key={value} value={value}>{value === 'external_card_terminal' ? 'External card terminal reversal' : label}</option>)}</select></label>
        <label>Returned amount in INR<input name="amount" inputMode="decimal" required /></label>
        <label>Returned at (device time zone)<input name="returnedAt" type="datetime-local" step="1" required /></label>
        <ReferenceField name="external">Return movement reference</ReferenceField>
        <label>Destination basis<select name="destination"><option value="original_payer">Original payer</option>
          <option value="independently_authorized">Independently authorized destination</option></select></label>
        <ReferenceField name="destinationProof">Destination evidence reference</ReferenceField>
      </CaseForm></details>
    </section>}
    {data.evidence?.map((row) => <section className="commerce-panel" key={row.reference}><h2>Return evidence</h2>
      <p>{statuses[row.status]} · {methods[row.method]} · {money(row.amountMinor)}</p>
      <p>{row.maskedReference} · {stamp(row.returnedAt)} · Recorded by {row.recordedBy}</p>
      <p>{row.destinationKind.replaceAll('_', ' ')} · {row.maskedDestination}</p>
      {(row.canReview || row.canResolve) && <CaseForm path={api(reference, row.canResolve ? 'resolve_evidence' : 'verify')}
        title={row.canResolve ? 'Resolve disputed return evidence' : 'Review confirmed returned funds'} done={done} body={(form) => ({
        evidenceReference: row.reference, reviewReference: form.get('proof'), confirmedReturn: form.has('confirmed'), confirmedDestination: form.has('destination'),
      })}><ReferenceField name="proof">Independent return evidence reference</ReferenceField>
        <Check name="confirmed">I independently confirmed this return movement.</Check>
        <label className="commerce-check"><input name="destination" type="checkbox" /> I confirmed the authorized destination.</label>
      </CaseForm>}{row.canReview && <details><summary>Invalidate evidence</summary>
        <CaseForm path={api(reference, 'invalidate')} title="Confirm no returned funds" done={done} body={(form) => ({
          evidenceReference: row.reference, reviewReference: form.get('proof'), confirmedNoReturn: form.has('confirmed'),
        })}><ReferenceField name="proof">Independent evidence reference</ReferenceField><Check name="confirmed">This attempt represents no returned funds.</Check></CaseForm>
      </details>}
    </section>)}
    {data.canRelease && <section className="commerce-panel"><h2>Release unused reservation</h2>
      <CaseForm path={api(reference, 'withdraw')} title="Release reservation" done={done} body={(form) => ({
        reviewReference: form.get('proof'), confirmedNoReturn: form.has('confirmed'),
      })}><ReferenceField name="proof">Independent no-return evidence reference</ReferenceField><Check name="confirmed">I independently confirmed no returned funds.</Check></CaseForm>
    </section>}
    {data.canFinalize && <section className="commerce-panel"><h2>Resolution pending</h2><p>Finalization uses the verified evidence already on record.</p>
      <CaseForm path={api(reference, 'finalize')} title="Retry finalization" done={done} body={() => ({})} /></section>}
    {data.canAudit && <Audit orderReference={data.orderReference} />}</>}
  </div>;
}

type AuditEntry = { action: string; at: string; actor: string; reference: string; detail: Record<string, unknown> };
function Audit({ orderReference }: { orderReference: string }) {
  const action = useCommerceAction();
  const [entries, setEntries] = useState<AuditEntry[] | null>(null);
  const [next, setNext] = useState<number | null>(0);
  return <section className="commerce-panel"><h2>Financial audit history</h2>
    {next !== null && <button className="button button--ghost" disabled={action.pending} onClick={() => void action.run(async () => {
      const data = await commerce<{ events: AuditEntry[]; nextOffset: number | null }>(`sales/orders/${orderReference}/audit/?offset=${next}`);
      setEntries((current) => [...current ?? [], ...data.events]); setNext(data.nextOffset);
    })}>{entries ? 'Load more audit events' : 'Read financial audit'}</button>}
    <ActionFeedback action={action} />
    {entries && <ol className="commerce-list">{entries.map((entry, index) => <li key={index}><div>
      <p>{entry.action.replaceAll('_', ' ')} · {stamp(entry.at)} · {entry.actor}</p><p className="commerce-reference">{entry.reference}</p>
      {Object.entries(entry.detail).map(([key, value]) => <p key={key}>{key} · {key.endsWith('Minor') && typeof value === 'number' ? money(value) : String(value)}</p>)}
    </div></li>)}</ol>}
  </section>;
}

export function FinancialCaseQueue({ reconciliation }: { reconciliation: boolean }) {
  const [status, setStatus] = useState('');
  const [reference, setReference] = useState('');
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const filters = reconciliation ? ['open', 'under_review', 'resolved'] : ['requested', 'approved', 'rejected', 'withdrawn', 'resolution_pending'];
  const path = `sales/${reconciliation ? 'reconciliations' : 'refunds'}/?` + new URLSearchParams({ status, reference, offset: String(offset) });
  const { result, retry } = useRequest(path + '|' + revision, read<{ cases?: Reconciliation[]; refunds?: Refund[]; nextOffset: number | null; untrackedPayments?: string[] }>);
  return <section className="commerce-panel"><h2>{reconciliation ? 'Reconciliation queue' : 'Refund queue'}</h2>
    <form className="commerce-controls" onSubmit={(event) => { event.preventDefault(); setOffset(0); setReference(String(new FormData(event.currentTarget).get('reference')).trim()); }}>
      <label>Order or case reference<input name="reference" type="search" /></label>
      <label>Case status<select value={status} onChange={(event) => { setOffset(0); setStatus(event.target.value); }}><option value="">All cases</option>
        {filters.map((value) => <option key={value} value={value}>{statuses[value] ?? 'Resolution pending'}</option>)}</select></label>
      <button className="button button--ghost">Search cases</button>
    </form>
    <Notice result={result} retry={retry} />
    {result.state === 'ready' && <>
      {!(result.value.refunds?.length || result.value.cases?.length) && <p>No matching cases.</p>}
      <ul className="commerce-list">
        {result.value.refunds?.map((row) => <li key={row.reference}><RefundSummary data={row} staff /><Link to={refundLink(row.reference)}>Review {row.reference}</Link></li>)}
        {result.value.cases?.map((row) => <li key={row.reference}><div><p>{statuses[row.kind]} · {statuses[row.status]}</p>
          <p>{row.orderReference}</p>{row.confirmedReceivedMinor !== null && <p>{money(row.confirmedReceivedMinor)}</p>}</div>
          <Link to={reconciliationLink(row.reference)}>Review {row.reference}</Link></li>)}
      </ul>
      <div className="commerce-controls">
        {offset > 0 && <button className="button button--ghost" onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</button>}
        {result.value.nextOffset !== null && <button className="button button--ghost" onClick={() => setOffset(result.value.nextOffset ?? 0)}>Next</button>}
      </div>
      {result.value.untrackedPayments?.length ? <details><summary>Existing unallocated payments without a case</summary>
        <CaseForm path="sales/reconciliations/" title="Open case for received funds" body={(form) => ({ paymentReference: form.get('payment') })}
          done={() => setRevision((value) => value + 1)}><label>Payment reference<select name="payment">
            {result.value.untrackedPayments.map((payment) => <option key={payment}>{payment}</option>)}</select></label></CaseForm>
      </details> : null}
    </>}
  </section>;
}

export function ReconciliationRoute() {
  const { reference = '' } = useParams();
  return <CommerceGate staff>{(user) => <ReconciliationDetail key={user.id + reference} reference={reference} />}</CommerceGate>;
}

function ReconciliationDetail({ reference }: { reference: string }) {
  const path = `sales/reconciliations/${reference}/`;
  const [revision, setRevision] = useState(0);
  const { result, retry } = useRequest(path + '|' + revision, read<{ case: Reconciliation }>);
  const data = result.state === 'ready' ? result.value.case : null;
  const done = () => setRevision((value) => value + 1);
  return <div className="wrap commerce-page"><Link to="/commerce?tab=reconciliation">Back to reconciliation</Link><h1>Reconciliation case</h1>
    <Notice result={result} retry={retry} />
    {data && <><section className="commerce-panel"><p>{statuses[data.kind]} · {statuses[data.status]}</p><p className="commerce-reference">{data.reference}</p>
      <p>Opened {stamp(data.openedAt)}{data.outcome && <> · {data.outcome.replaceAll('_', ' ')}</>}</p>
      {data.reason && <p>{data.reason.replaceAll('_', ' ')}</p>}{data.maskedReference && <p>Evidence {data.maskedReference}</p>}
      {data.confirmedReceivedMinor !== null && <p>Confirmed received amount {money(data.confirmedReceivedMinor)}</p>}
      <Link to={orderPath(data.orderReference, true)}>View order and refund eligibility</Link>
      {data.refundReference && <Link to={refundLink(data.refundReference)}>View return evidence</Link>}
    </section>
    {data.canReview && <section className="commerce-panel"><h2>Case disposition</h2>
      {data.status === 'open' && <CaseForm path={path} title="Start independent review" body={() => ({ action: 'start' })} done={done} />}
      <CaseForm path={path} title="Escalate unresolved case" body={() => ({ action: 'escalate' })} done={done} />
      {data.kind !== 'received_funds' && <CaseForm path={path} title="Confirm duplicate movement" done={done} body={(form) => ({
        action: data.kind === 'duplicate_claim' ? 'confirm_duplicate' : 'confirm_duplicate_return',
        proofReference: form.get('proof'), confirmed: form.has('confirmed'),
      })}><ReferenceField name="proof">Independent reconciliation reference</ReferenceField>
        <Check name="confirmed">I confirmed this is the same underlying money movement.</Check></CaseForm>}
    </section>}
    </>}
  </div>;
}

export function AdjustmentRoute({ staff }: { staff: boolean }) {
  const { reference = '', adjustment = '' } = useParams();
  return <CommerceGate staff={staff}>{(user) => <AdjustmentView key={user.id + adjustment} reference={reference} adjustment={adjustment} staff={staff} />}</CommerceGate>;
}

function AdjustmentView({ reference, adjustment, staff }: { reference: string; adjustment: string; staff: boolean }) {
  const path = `${staff ? 'sales' : 'orders'}/adjustments/${encodeURIComponent(adjustment)}/`;
  const { result, retry } = useRequest(path, read<ReturnDocument>);
  const doc = result.state === 'ready' && result.value.reference === adjustment && result.value.snapshot?.synthetic === true &&
    result.value.snapshot.orderReference === reference ? result.value : null;
  const snapshot = doc?.snapshot;
  return <div className="wrap commerce-page financial-page">
    <div className="financial-screen commerce-controls"><Link to={orderPath(reference, staff)}>Back to order</Link></div>
    <h1 className="financial-screen">Financial adjustment</h1><Notice result={result} retry={retry} />
    {result.state === 'ready' && !doc && <p>Adjustment unavailable.</p>}
    {doc && snapshot && <><div className="financial-screen financial-toolbar"><button className="button" onClick={() => window.print()}>Print adjustment</button>
      <p>Choose Save as PDF in the browser print dialog.</p></div>
      <article className="financial-paper financial-invoice" data-printable aria-label="Demonstration adjustment">
        <header className="financial-letterhead"><Brand tone="dark" variant="navigation" /><div><h2>{snapshot.originalInvoiceReference ? 'Invoice adjustment' : 'Return acknowledgment'}</h2>
          <p className="commerce-reference">{doc.reference}</p><p>Issued {stamp(doc.issuedAt, 'UTC')} UTC</p></div></header>
        <p className="financial-demo">{snapshot.notice}</p><dl className="financial-facts">
          <div><dt>Order</dt><dd>{snapshot.orderReference}</dd></div><div><dt>Payment</dt><dd>{snapshot.paymentReference}</dd></div>
          <div><dt>Refund</dt><dd>{snapshot.refundReference}</dd></div><div><dt>Return record</dt><dd>{snapshot.returnReference}</dd></div>
          <div><dt>External return</dt><dd>{methods[snapshot.method]} · {snapshot.maskedExternalReference}</dd></div>
          <div><dt>Independently verified</dt><dd>{stamp(snapshot.verifiedAt, 'UTC')} UTC</dd></div>
          <div><dt>Returned amount</dt><dd>{money(snapshot.amountMinor)} · {snapshot.currency}</dd></div>
          {snapshot.invoiceSnapshot && <><div><dt>Original invoice</dt><dd>{snapshot.originalInvoiceReference}</dd></div>
            <div><dt>Purchased membership</dt><dd>{snapshot.invoiceSnapshot.plan.name} · Version {snapshot.invoiceSnapshot.plan.version} · {snapshot.invoiceSnapshot.interval}</dd></div>
            <div><dt>Original gross amount</dt><dd>{money(snapshot.invoiceSnapshot.grossAmountMinor)}<p>{snapshot.invoiceSnapshot.taxDisclosure}</p></dd></div>
            <div><dt>Original taxable base</dt><dd>{money(snapshot.invoiceSnapshot.baseAmountMinor)}</dd></div>
            <div><dt>Original tax included</dt><dd>{money(snapshot.invoiceSnapshot.taxAmountMinor)} · {snapshot.invoiceSnapshot.taxTreatment.replaceAll('_', ' ')}</dd></div>
            {snapshot.invoiceSnapshot.taxComponents.map((part) => <div key={part.code}><dt>{part.label}</dt><dd>{money(part.amountMinor)}</dd></div>)}
          </>}
        </dl>
      </article></>}
  </div>;
}
