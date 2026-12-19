import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { PublicRequestError, useRequest } from '../catalogue/useRequest';
import { Brand } from '../components/Brand';
import { ReceiptPrinter } from '../components/ReceiptPrinter';
import { taxDisclosure } from '../memberships/Pricing';
import { commerce, CommerceError, methods, orderApi, orderPath, orderRef, paymentRef, type Documents } from './api';
import { CommerceGate, LoadError, Total, money, stamp } from './ui';
import './financial-documents.css';

const demoNotice = 'DEMONSTRATION DOCUMENT — NOT A STATUTORY TAX INVOICE';
const taxTreatments: Record<string, string> = {
  taxable: 'Taxable (inclusive)', exempt: 'Exempt', zero_rated: 'Zero-rated', unregistered: 'Unregistered supplier',
};

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}
const text = (value: unknown): value is string => typeof value === 'string';
const instant = (value: unknown) => text(value) && /(?:Z|[+-]\d\d:\d\d)$/.test(value) && Number.isFinite(Date.parse(value));
const minor = (value: unknown) => typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;

function issuedDocument(value: unknown, reference: RegExp) {
  return record(value) && text(value.reference) && reference.test(value.reference) && instant(value.issuedAt);
}

function documentPair(value: unknown, reference: string): value is Documents {
  if (!record(value) || !issuedDocument(value.invoice, /^INV-[0-9A-F]{30}$/) ||
      !issuedDocument(value.receipt, /^RCP-[0-9A-F]{30}$/) || !record(value.snapshot)) return false;
  const data = value.snapshot;
  return data.synthetic === true && data.notice === demoNotice && data.taxDisclosure === taxDisclosure &&
    data.orderReference === reference && text(data.paymentReference) && paymentRef.test(data.paymentReference) &&
    text(data.subscriptionReference) && /^SUB-[0-9A-F]{31}$/.test(data.subscriptionReference) &&
    instant(data.verifiedAt) && instant(data.receivedAt) && record(data.plan) && text(data.plan.name) &&
    minor(data.plan.version) && record(data.customer) && text(data.customer.name) && text(data.customer.email) &&
    record(data.issuer) && text(data.issuer.name) && (data.venue === null || record(data.venue) && text(data.venue.name)) &&
    (data.interval === 'monthly' || data.interval === 'annual') && data.currency === 'INR' &&
    text(data.taxTreatment) && Object.hasOwn(taxTreatments, data.taxTreatment) &&
    [data.grossAmountMinor, data.totalPaidMinor, data.baseAmountMinor, data.taxAmountMinor].every(minor) &&
    Array.isArray(data.taxComponents) && data.taxComponents.every((part: unknown) =>
      record(part) && text(part.code) && text(part.label) && minor(part.amountMinor)) &&
    text(data.method) && Object.hasOwn(methods, data.method) &&
    (data.maskedExternalReference === null || text(data.maskedExternalReference) && /^••••[A-Z0-9]{4}$/.test(data.maskedExternalReference));
}

function useDocuments(reference: string, staff: boolean) {
  const load = useCallback(async (_key: string, signal: AbortSignal) => {
    if (!orderRef.test(reference)) return null;
    try {
      const data = await commerce<unknown>(orderApi(reference, staff) + 'receipt/', { signal });
      if (!documentPair(data, reference)) throw new PublicRequestError('The issued documents could not be read.');
      return data;
    } catch (error) {
      if (error instanceof CommerceError && error.code === 'receipt_not_found') return null;
      throw error;
    }
  }, [reference, staff]);
  return useRequest(reference, load);
}

function DateTime({ value }: { value: string }) {
  return <time dateTime={value}>{stamp(value, 'UTC')} UTC</time>;
}

function Fact({ label, children, reference = false }: { label: string; children: ReactNode; reference?: boolean }) {
  return <div><dt>{label}</dt><dd className={reference ? 'commerce-reference' : undefined}>{children}</dd></div>;
}

function DocumentHeader({ title, reference, issuedAt }: { title: string; reference: string; issuedAt: string }) {
  return <header className="financial-letterhead">
    <Brand tone="dark" variant="navigation" />
    <div><h2>{title}</h2><p className="commerce-reference">{reference}</p><p>Issued <DateTime value={issuedAt} /></p></div>
  </header>;
}

function ReceiptPaper({ documents, printable }: { documents: Documents; printable: boolean }) {
  const { receipt, snapshot } = documents;
  return <article className="financial-paper financial-receipt" aria-label="Verified payment receipt" data-printable={printable || undefined}>
    <DocumentHeader title="Payment receipt" reference={receipt.reference} issuedAt={receipt.issuedAt} />
    <p className="financial-demo">{snapshot.notice}</p>
    <p className="financial-verified">✓ Verified payment</p>
    <Total amount={snapshot.totalPaidMinor} interval={snapshot.interval} />
    <dl className="financial-facts">
      <Fact label="Membership">{snapshot.plan.name} · Version {snapshot.plan.version}</Fact>
      <Fact label="Billing">{snapshot.interval === 'annual' ? 'Annual' : 'Monthly'} · INR</Fact>
      <Fact label="Order" reference>{snapshot.orderReference}</Fact>
      <Fact label="Payment" reference>{snapshot.paymentReference}</Fact>
      <Fact label="Payment method">{methods[snapshot.method]}{snapshot.maskedExternalReference && <> · {snapshot.maskedExternalReference}</>}</Fact>
      <Fact label="Verified at"><DateTime value={snapshot.verifiedAt} /></Fact>
      <Fact label="Issued by">{snapshot.issuer.name}</Fact>
      {snapshot.venue && <Fact label="Venue">{snapshot.venue.name}</Fact>}
    </dl>
  </article>;
}

function FinancialReceipt({ documents, printable = false, animate = false }: { documents: Documents; printable?: boolean; animate?: boolean }) {
  const [play, setPlay] = useState(animate ? 1 : 0);
  return <div className="financial-terminal">
    <div key={play} data-play={play > 0} className="financial-output">
      <ReceiptPrinter />
      <ReceiptPaper documents={documents} printable={printable} />
    </div>
    <button type="button" className="button button--ghost financial-replay" onClick={() => setPlay(play + 1)}>Replay receipt animation</button>
  </div>;
}

function InvoicePaper({ documents }: { documents: Documents }) {
  const { invoice, snapshot } = documents;
  return <article className="financial-paper financial-invoice" aria-label="Demonstration invoice" data-printable>
    <DocumentHeader title="Membership invoice" reference={invoice.reference} issuedAt={invoice.issuedAt} />
    <p className="financial-demo">{snapshot.notice}</p>
    <dl className="financial-facts">
      <Fact label="Billed to">{[snapshot.customer.name, snapshot.customer.email].filter(Boolean).join(' · ')}</Fact>
      <Fact label="Issued by">{snapshot.issuer.name}</Fact>
      {snapshot.venue && <Fact label="Venue">{snapshot.venue.name}</Fact>}
      <Fact label="Order" reference>{snapshot.orderReference}</Fact>
      <Fact label="Payment" reference>{snapshot.paymentReference}</Fact>
      <Fact label="Subscription" reference>{snapshot.subscriptionReference}</Fact>
      <Fact label="Tax treatment (demo)">{taxTreatments[snapshot.taxTreatment]}</Fact>
    </dl>
    <table className="financial-line-items">
      <caption className="sr-only">Purchased membership</caption>
      <thead><tr><th scope="col">Description</th><th scope="col">Billing period</th><th scope="col">Amount (INR)</th></tr></thead>
      <tbody><tr><th scope="row">{snapshot.plan.name} · Version {snapshot.plan.version}</th>
        <td>{snapshot.interval === 'annual' ? 'Annual' : 'Monthly'}</td><td><Total amount={snapshot.grossAmountMinor} /></td></tr></tbody>
    </table>
    <dl className="financial-facts financial-totals">
      <Fact label="Taxable base">{money(snapshot.baseAmountMinor)}</Fact>
      <Fact label="Tax included">{money(snapshot.taxAmountMinor)}</Fact>
      {snapshot.taxComponents.map((part) => <Fact label={part.label} key={part.code}>{money(part.amountMinor)}</Fact>)}
      <Fact label="Total payable"><Total amount={snapshot.grossAmountMinor} /></Fact>
      <Fact label="Verified amount paid">{money(snapshot.totalPaidMinor)}</Fact>
    </dl>
  </article>;
}

export function VerifiedOrderReceipt({ reference }: { reference: string }) {
  const { result, retry } = useDocuments(reference, false);
  if (result.state === 'loading') return <p role="status">Loading issued receipt…</p>;
  if (result.state === 'error') return <LoadError message={result.message} refresh={retry} />;
  if (!result.value) return null;
  return <FinancialReceipt documents={result.value} animate />;
}

export function DocumentsRoute({ staff = false }: { staff?: boolean }) {
  const { reference = '' } = useParams();
  return <CommerceGate staff={staff}>{(user) => <DocumentPage key={user.id + ':' + reference} reference={reference} staff={staff} />}</CommerceGate>;
}

function DocumentPage({ reference, staff }: { reference: string; staff: boolean }) {
  const [query] = useSearchParams();
  const kind = query.get('view') === 'invoice' ? 'invoice' : 'receipt';
  const heading = useRef<HTMLHeadingElement>(null);
  const { result, retry } = useDocuments(reference, staff);
  useEffect(() => {
    const frame = requestAnimationFrame(() => heading.current?.focus({ preventScroll: true }));
    return () => cancelAnimationFrame(frame);
  }, [kind]);
  const documents = result.state === 'ready' ? result.value : null;
  return <div className="wrap commerce-page financial-page">
    <div className="financial-screen commerce-controls"><Link to={orderPath(reference, staff)}>Back to order</Link>
      <Link to={staff ? '/commerce?tab=orders' : '/account/orders'}>{staff ? 'Commerce workspace' : 'My membership orders'}</Link></div>
    <h1 ref={heading} tabIndex={-1} className="financial-screen">Invoice and payment receipt</h1>
    {result.state === 'loading' && <p role="status">Loading issued financial documents…</p>}
    {result.state === 'error' && <LoadError message={result.message} refresh={retry} />}
    {result.state === 'ready' && !documents && <p>Issued financial documents are unavailable for this order.</p>}
    {documents && <>
      <div className="financial-screen financial-toolbar">
        <nav className="commerce-nav" aria-label="Financial documents">
          <Link to="?view=receipt" aria-current={kind === 'receipt' ? 'page' : undefined}>Receipt</Link>
          <Link to="?view=invoice" aria-current={kind === 'invoice' ? 'page' : undefined}>Invoice</Link>
        </nav>
        <button type="button" className="button" onClick={() => window.print()}>Print {kind}</button>
        <p>Choose Save as PDF in the browser print dialog to save a copy.</p>
      </div>
      {kind === 'receipt' ? <FinancialReceipt documents={documents} printable /> : <InvoicePaper documents={documents} />}
    </>}
  </div>;
}
