import { useId, useRef, useState, type FormEvent } from 'react';
import { useRequest } from '../catalogue/useRequest';
import { useIdentity } from '../identity/Session';
import { clubRequest, type Workspace } from './api';
import { RequestNotice } from './PublicClubs';
import '../reservations/reservation.css';

export function OwnerBookingCancellation({ api, row, onSaved }: {
  api: string; row: Workspace['reservations'][number]; onSaved: () => void;
}) {
  const { session } = useIdentity();
  const dialog = useRef<HTMLDialogElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const keep = useRef<HTMLButtonElement>(null);
  const pending = useRef(false);
  const title = useId();
  const [busy, setBusy] = useState(false);
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');

  async function cancel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    if (!reason.trim()) { setError('Enter a reason for cancelling the reservation.'); return; }
    pending.current = true;
    setBusy(true);
    setError('');
    try {
      await clubRequest(api + 'reservations/' + encodeURIComponent(row.reference) + '/cancel/', {
        method: 'POST', csrf: session?.csrfToken, data: { reason },
      });
      dialog.current?.close();
      onSaved();
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  return <>
    <div className="club-actions"><button ref={trigger} className="button button--ghost" type="button"
      aria-label={'Cancel reservation ' + row.reference} onClick={() => {
        setError(''); setReason(''); dialog.current?.showModal(); keep.current?.focus();
      }}>Cancel reservation</button></div>
    <dialog className="cancellation-dialog" ref={dialog} aria-labelledby={title}
      onCancel={event => { if (pending.current) event.preventDefault(); }}
      onClose={() => trigger.current?.focus()}>
      <form onSubmit={event => void cancel(event)}>
        <h2 id={title}>Cancel this reservation?</h2>
        <p>{row.reference} · {row.facility}</p>
        <p>The time slot will be released on confirmation. The athlete will see the reason in booking history.</p>
        <label>Reason for cancellation<textarea value={reason} disabled={busy} required maxLength={200} rows={3}
          onChange={event => setReason(event.target.value)} /></label>
        {error && <p role="alert">{error}</p>}
        <div className="reservation-actions">
          <button ref={keep} type="button" className="button button--ghost" disabled={busy} onClick={() => dialog.current?.close()}>Keep reservation</button>
          <button className="button" disabled={busy}>{busy ? 'Cancelling…' : 'Confirm cancellation'}</button>
        </div>
      </form>
    </dialog>
  </>;
}

const intervals = [['monthly', 'Monthly'], ['annual', 'Annual']] as const;
const benefitKinds = [
  ['member_access', 'Member access'], ['athlete_pass', 'Digital athlete pass'], ['membership_history', 'Membership history'],
  ['facility_discount', 'Facility discount'], ['coaching_discount', 'Coaching discount'],
  ['booking_priority', 'Booking privilege'], ['programme_eligibility', 'Programme eligibility'],
] as const;
type Benefit = {
  kind: string; status: string; name: string; description: string; discountBps: number | null;
};
type Plan = {
  slug: string; version: number; state: 'published' | 'retired'; name: string; summary: string; description: string;
  availability: { acceptsNewPurchases: boolean };
  prices: { interval: string; amountMinor: number }[]; benefits: Benefit[];
};
const loadPlans = (key: string, signal: AbortSignal) => clubRequest<{ plans: Plan[] }>(key, { signal });
const defaultBenefit: Benefit = { kind: 'member_access', status: 'descriptive', name: '', description: '', discountBps: null };

function PlanForm({ plan, endpoint, onSaved }: {
  plan?: Plan; endpoint: string; onSaved: (message: string) => void;
}) {
  const { session } = useIdentity();
  const creationId = useRef<string | null>(null);
  const inFlight = useRef(false);
  const [benefits, setBenefits] = useState(plan?.benefits ?? [defaultBenefit]);
  const [deactivate, setDeactivate] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  function editBenefit(index: number, values: Partial<Benefit>) {
    setBenefits(current => current.map((benefit, position) => position === index ? { ...benefit, ...values } : benefit));
  }

  async function save(terms: object | null) {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError('');
    try {
      if (!plan && !creationId.current) creationId.current = crypto.randomUUID();
      await clubRequest(endpoint + (plan ? encodeURIComponent(plan.slug) + '/' : ''), {
        method: plan ? 'PATCH' : 'POST', csrf: session?.csrfToken,
        data: plan ? { version: plan.version, terms } : { creationId: creationId.current, terms },
      });
      onSaved(terms ? 'Membership terms published.' : 'Membership plan deactivated.');
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const prices = intervals.flatMap(([interval]) => {
      const value = fields.get(interval);
      return typeof value === 'string' && value !== '' ? [{ interval, amountMinor: Number(value) }] : [];
    });
    if (!prices.length) { setError('Enter at least one monthly or annual price.'); return; }
    void save({
      name: fields.get('name'), summary: fields.get('summary'), description: fields.get('description'),
      acceptsNewPurchases: fields.has('acceptsNewPurchases'), prices, benefits,
    });
  }

  return <form onSubmit={submit}>
    <h3>{plan ? 'Edit membership terms' : 'Create a membership plan'}</h3>
    <p>Publishing creates a new version. Purchased terms and existing subscriptions keep their original version.</p>
    <div className="club-fields">
      <label>Plan name<input name="name" required maxLength={90} defaultValue={plan?.name} /></label>
      <label>Summary<input name="summary" required maxLength={240} defaultValue={plan?.summary} /></label>
      <label>Description<textarea name="description" required maxLength={4000} defaultValue={plan?.description} /></label>
      {intervals.map(([interval, label]) => <label key={interval}>{label} price in paise
        <input name={interval} type="number" min={0} max={Number.MAX_SAFE_INTEGER} step={1}
          defaultValue={plan?.prices.find(price => price.interval === interval)?.amountMinor} />
      </label>)}
      <label className="club-inline"><input name="acceptsNewPurchases" type="checkbox"
        defaultChecked={plan?.availability.acceptsNewPurchases ?? true} /> Accept new purchases where checkout is enabled</label>
    </div>
    {benefits.map((benefit, index) => {
      const discount = benefit.kind.endsWith('_discount');
      return <fieldset key={index} className="club-fieldset">
        <legend>Benefit {index + 1}</legend>
        <div className="club-fields">
          <label>Benefit type<select value={benefit.kind} onChange={event => {
            const kind = event.target.value;
            editBenefit(index, { kind, status: kind.endsWith('_discount') ? 'planned' : 'descriptive', discountBps: null });
          }}>{benefitKinds.map(([kind, label]) => <option key={kind} value={kind}>{label}</option>)}</select></label>
          <label>Benefit name<input required maxLength={100} value={benefit.name} onChange={event => editBenefit(index, { name: event.target.value })} /></label>
          <label>Benefit description<textarea required maxLength={320} value={benefit.description}
            onChange={event => editBenefit(index, { description: event.target.value })} /></label>
          {discount && <label>Planned discount in basis points<input required type="number" min={1} max={10000}
            value={benefit.discountBps ?? ''} onChange={event => editBenefit(index, { discountBps: event.target.value ? Number(event.target.value) : null })} /></label>}
        </div>
        {benefits.length > 1 && <button type="button" className="button button--ghost"
          onClick={() => setBenefits(current => current.filter((_, position) => position !== index))}>Remove benefit {index + 1}</button>}
      </fieldset>;
    })}
    <div className="club-actions">
      <button type="button" className="button button--ghost" disabled={benefits.length >= benefitKinds.length}
        onClick={() => setBenefits(current => [...current, defaultBenefit])}>Add benefit</button>
      <button className="button" disabled={busy}>{busy ? 'Saving…' : 'Publish terms'}</button>
      {plan?.state === 'published' && !deactivate && <button type="button" className="button button--ghost"
        disabled={busy} onClick={() => setDeactivate(true)}>Deactivate plan</button>}
    </div>
    {deactivate && <div className="clubs-notice">
      <p>Deactivate this plan for new purchases? Existing subscriptions keep their terms.</p>
      <div className="club-actions">
        <button type="button" className="button button--ghost" disabled={busy} onClick={() => setDeactivate(false)}>Keep plan</button>
        <button type="button" className="button" disabled={busy} onClick={() => void save(null)}>Confirm deactivation</button>
      </div>
    </div>}
    {error && <p role="alert" className="clubs-notice">{error}</p>}
  </form>;
}

export function OwnerMemberships({ api }: { api: string }) {
  const endpoint = api + 'membership-plans/';
  const { result, retry, reload, previous } = useRequest(endpoint, loadPlans);
  const [selected, setSelected] = useState('');
  const [notice, setNotice] = useState('');
  const plans = result.state === 'ready' ? result.value.plans : previous?.plans;
  const plan = plans?.find(item => item.slug === selected);
  return <section className="club-card">
    <h2>Membership plans</h2>
    {result.state === 'loading' && <p role="status">Loading membership plans…</p>}
    {result.state === 'error' && <RequestNotice message={result.message} retry={retry} />}
    {notice && <p role="status">{notice}</p>}
    {plans && <>
      <div className="club-fields">
        <label>Choose a plan<select value={selected} onChange={event => { setNotice(''); setSelected(event.target.value); }}>
          <option value="">New plan</option>
          {plans.map(item => <option key={item.slug} value={item.slug}>{item.name} · {item.state}</option>)}
        </select></label>
      </div>
      {result.state === 'ready' && <PlanForm key={`${selected}-${plan?.version}`} plan={plan} endpoint={endpoint}
        onSaved={message => { setNotice(message); reload(); }} />}
    </>}
  </section>;
}
