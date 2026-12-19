import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useIdentity } from '../identity/Session';
import type { User } from '../identity/api';
import { formatPaise, taxDisclosure } from '../memberships/Pricing';
import { authPath, isCustomer } from '../reservations/api';
import { commerce, CommerceError, commerceSession, hasCommerceRole, sessionErrors, type Order } from './api';

export function CommerceGate({ staff = false, children }: { staff?: boolean; children: (user: User) => ReactNode }) {
  const { session, loading, error, refresh } = useIdentity();
  const { pathname, search } = useLocation();
  useEffect(() => {
    const update = () => { void refresh(); };
    commerceSession.addEventListener('refresh', update);
    return () => commerceSession.removeEventListener('refresh', update);
  }, [refresh]);
  const user = session?.user;
  const next = pathname + search;
  if (loading && !session) return <p className="wrap route-loading" role="status">Loading your session…</p>;
  if (error) return <section className="wrap empty-page"><h1>Account unavailable</h1><p role="alert">{error}</p>
    <button className="button" onClick={() => void refresh()}>Retry session</button></section>;
  if (!user?.emailVerified) return <section className="wrap empty-page"><h1>{user ? 'Verify your email' : 'Sign in to continue'}</h1>
    <Link className="button" to={authPath(user ? 'verify-email' : 'login', next)}>{user ? 'Verify email' : 'Sign in'}</Link></section>;
  if (!(staff ? hasCommerceRole(user) : isCustomer(user))) return <section className="wrap empty-page">
    <h1>Access unavailable</h1><p>{staff ? 'This workspace requires a venue commerce role.' : 'A verified customer account is required.'}</p>
    <Link to="/account">Back to your account</Link></section>;
  return <>{children(user)}</>;
}

export function useCommerceAction() {
  const { session, refresh } = useIdentity();
  const busy = useRef(false);
  const intent = useRef<{ fingerprint: string; key: string; uncertain: boolean } | undefined>(undefined);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<CommerceError>();
  const [message, setMessage] = useState('');
  async function run(operation: () => Promise<void>) {
    if (busy.current) return;
    busy.current = true;
    setPending(true); setError(undefined); setMessage('');
    try { await operation(); }
    catch (failure) {
      const result = failure instanceof CommerceError ? failure : new CommerceError((failure as Error).message, 'invalid_input');
      setError(result);
      if (sessionErrors.includes(result.code)) void refresh();
    } finally { busy.current = false; setPending(false); }
  }
  async function send<T>(path: string, body: object, options: { persistent?: boolean; method?: 'PATCH' } = {}) {
    if (!session?.csrfToken) throw new CommerceError('Refresh your session and try again.', 'authentication_required');
    const fingerprint = JSON.stringify([session.user?.id, path, body]);
    if (intent.current?.uncertain && intent.current.fingerprint !== fingerprint) {
      throw new CommerceError('Retry the original submission to resolve its outcome before changing the details.', 'unavailable', true);
    }
    let savedKey: string | null = null;
    // Only checkout persists an opaque key against the public plan selection, scoped to the session's account.
    const slot = options.persistent ? 'sportsync-checkout:' + fingerprint : '';
    if (slot) { try { savedKey = sessionStorage.getItem(slot); } catch { /* Optional session storage. */ } }
    const key = intent.current?.fingerprint === fingerprint ? intent.current.key : savedKey ?? crypto.randomUUID();
    const attempt = { fingerprint, key, uncertain: false };
    intent.current = attempt;
    if (slot) { try { sessionStorage.setItem(slot, key); } catch { /* Optional session storage. */ } }
    try {
      const data = await commerce<T>(path, { csrf: session.csrfToken, body, key, method: options.method });
      intent.current = undefined;
      if (slot) { try { sessionStorage.removeItem(slot); } catch { /* Optional session storage. */ } }
      return data;
    } catch (failure) {
      attempt.uncertain = failure instanceof CommerceError && failure.uncertain;
      throw failure;
    }
  }
  return { pending, error, message, setMessage, run, send };
}

export function ActionFeedback({ action }: { action: ReturnType<typeof useCommerceAction> }) {
  return <>
    {action.error && <p className="commerce-feedback" role="alert">{action.error.message}</p>}
    {action.message && <p className="commerce-feedback" role="status">{action.message}</p>}
    {action.error?.code === 'fresh_authentication_required' && <FreshProof />}
  </>;
}

function FreshProof() {
  const { post } = useIdentity();
  const action = useCommerceAction();
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const password = new FormData(form).get('password');
    form.reset();
    void action.run(async () => {
      await post('reauthenticate/', { password });
      action.setMessage('Password confirmed. Submit the original form again.');
    });
  }
  return <form className="commerce-form commerce-proof" onSubmit={submit}>
    <label>Current password<input name="password" required type="password" autoComplete="current-password" maxLength={512} /></label>
    <button className="button button--ghost" disabled={action.pending}>Confirm password</button>
    <p>Google-only accounts can set up a password in <Link to="/account?section=security">Account security</Link>.</p>
    {action.error && <p role="alert">{action.error.message}</p>}{action.message && <p role="status">{action.message}</p>}
  </form>;
}

export function Total({ amount, interval }: { amount: number; interval?: Order['interval'] }) {
  return <div className="member-price commerce-total"><div className="member-price-line">
    <strong>{money(amount)}</strong>{interval && <span>/{interval === 'annual' ? 'year' : 'month'}</span>}
  </div><p className="member-tax">{taxDisclosure}</p></div>;
}

export function LoadError({ message, refresh }: { message: string; refresh: () => void }) {
  return <div className="commerce-feedback"><p role="alert">{message}</p>
    <button className="button button--ghost" onClick={refresh}>Refresh</button></div>;
}

export function money(amount: number) { return Number.isSafeInteger(amount) && amount >= 0 ? formatPaise(BigInt(amount)) : 'Unavailable'; }
export function stamp(value: string, zone?: string) {
  const date = new Date(value);
  return Number.isFinite(date.valueOf()) ? new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: zone }).format(date) : 'Unavailable';
}
export function localStamp(value: FormDataEntryValue | null) {
  if (!value) return undefined;
  const date = new Date(String(value));
  if (!Number.isFinite(date.valueOf())) throw new Error('Enter a valid date and time.');
  return date.toISOString();
}
export function paise(value: FormDataEntryValue | null) {
  const match = /^(\d{1,14})(?:\.(\d{1,2}))?$/.exec(String(value).trim());
  if (!match) throw new Error('Enter an INR amount with up to two decimal places.');
  const minor = BigInt(match[1]) * 100n + BigInt((match[2] ?? '').padEnd(2, '0'));
  if (minor < 1n || minor > BigInt(Number.MAX_SAFE_INTEGER)) throw new Error('Enter a supported positive payment amount.');
  return Number(minor);
}

const states: Record<string, string> = {
  pending_payment: 'Pending payment', paid: 'Paid', expired: 'Expired', cancelled: 'Cancelled',
  submitted: 'Submitted · awaiting verification', verified: 'Verified payment', unreconciled: 'Reconciliation required', rejected: 'Claim rejected',
  new: 'New', contacted: 'Contacted', qualified: 'Qualified', order_initiated: 'Order initiated', closed_lost: 'Closed lost', converted: 'Converted',
};
export const stateName = (state: string) => states[state] ?? 'Status unavailable';
export function Status({ value }: { value: string }) { return <span className="commerce-status" data-state={value}>{stateName(value)}</span>; }
