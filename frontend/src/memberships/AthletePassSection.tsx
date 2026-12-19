import { useEffect, useState, type CSSProperties, type FormEvent, type PointerEvent } from 'react';
import { Link } from 'react-router-dom';
import { Brand } from '../components/Brand';
import { Icon } from '../components/Icon';
import { useIdentity } from '../identity/Session';
import type { User } from '../identity/api';
import { isCustomer } from '../reservations/api';
import {
  getCurrentAthletePass,
  getSubscriptions,
  PassApiError,
  rotateAthletePass,
  verifyAthletePassCode,
  type AthletePassRecord,
  type PassVerificationResult,
  type SubscriptionRecord,
} from './passApi';
import { BenefitList } from './Benefits';
import { membershipUrl } from './data';
import './athlete-pass.css';

function formatDate(iso: string, timeZone = 'Asia/Kolkata') {
  const parsed = Date.parse(iso);
  if (!Number.isFinite(parsed)) return iso;
  return new Intl.DateTimeFormat('en-IN', {
    day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', timeZone,
  }).format(new Date(parsed));
}

function formatMoney(currency: string, minor: number) {
  try {
    return new Intl.NumberFormat('en-IN', { style: 'currency', currency, minimumFractionDigits: 2 }).format(minor / 100);
  } catch {
    return currency + ' ' + (minor / 100).toFixed(2);
  }
}

function DepthPassCard({ pass, timeZone }: { pass: AthletePassRecord; timeZone?: string }) {
  const appearance = ['velocity-blue', 'championship-gold', 'titanium-silver'].includes(pass.plan.appearance)
    ? pass.plan.appearance
    : 'velocity-blue';

  function handleMove(event: PointerEvent<HTMLElement>) {
    if (event.pointerType !== 'mouse' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const xRatio = (event.clientX - rect.left) / Math.max(rect.width, 1);
    const yRatio = (event.clientY - rect.top) / Math.max(rect.height, 1);
    const tiltY = (xRatio - 0.5) * 9;
    const tiltX = (0.5 - yRatio) * 7;
    event.currentTarget.style.setProperty('--pass-light-x', `${Math.round(xRatio * 100)}%`);
    event.currentTarget.style.setProperty('--pass-light-y', `${Math.round(yRatio * 100)}%`);
    event.currentTarget.style.setProperty('--pass-tilt-x', `${tiltX.toFixed(2)}deg`);
    event.currentTarget.style.setProperty('--pass-tilt-y', `${tiltY.toFixed(2)}deg`);
  }

  function handleLeave(event: PointerEvent<HTMLElement>) {
    event.currentTarget.style.setProperty('--pass-tilt-x', '0deg');
    event.currentTarget.style.setProperty('--pass-tilt-y', '0deg');
  }

  return (
    <div className="depth-pass-shell">
      <article
        className="depth-pass-card"
        data-appearance={appearance}
        style={{} as CSSProperties}
        onPointerMove={handleMove}
        onPointerLeave={handleLeave}
      >
        <svg className="depth-pass-tracks" viewBox="0 0 560 280" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
          <path d="M24 310 264 58q34-36 98-36h210M60 310 294 74q34-36 98-36h180M96 310 324 90q34-36 98-36h150" />
        </svg>

        <div className="depth-pass-top">
          <Brand variant="compact" tone="light" />
          <span className="depth-pass-badge" data-valid={pass.isValid}>
            {pass.isValid ? 'Active credential' : pass.status}
          </span>
        </div>

        <div className="depth-pass-body">
          <div className="depth-pass-identity">
            <p className="depth-pass-tier">
              {pass.plan.tier} · v{pass.plan.version}
            </p>
            <h2 className="depth-pass-plan">{pass.plan.name}</h2>
            <p className="depth-pass-holder">{pass.athlete.name}</p>
            <p className="depth-pass-scope">
              {pass.scope.type === 'venue' && pass.scope.venue
                ? `Valid at ${pass.scope.venue.name}`
                : 'Global all-venue access'}
            </p>
          </div>

          <div className="depth-pass-credential">
            <Icon name="check" size={30} />
            <span className="depth-pass-token">{pass.tokenPreview}</span>
          </div>
        </div>

        <dl className="depth-pass-meta">
          <div>
            <dt>Pass reference</dt>
            <dd>{pass.reference}</dd>
          </div>
          <div>
            <dt>Valid until</dt>
            <dd>{formatDate(pass.validUntil, timeZone)}</dd>
          </div>
          <div>
            <dt>Check-ins</dt>
            <dd>{pass.verificationCount}</dd>
          </div>
        </dl>
      </article>
    </div>
  );
}

function StaffVerificationDesk({ user }: { user: User }) {
  const { session, refresh } = useIdentity();
  const [venueSlug, setVenueSlug] = useState(user.venueRoles[0]?.venueSlug ?? '');
  const [token, setToken] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<PassVerificationResult | null>(null);

  async function onVerify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !session?.csrfToken) return;
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const outcome = await verifyAthletePassCode(token.trim(), venueSlug.trim().toLowerCase(), session.csrfToken);
      setResult(outcome);
    } catch (failure) {
      if (failure instanceof PassApiError && ['authentication_required', 'verification_required', 'csrf_failed'].includes(failure.code)) {
        void refresh();
      }
      setError(failure instanceof Error ? failure.message : 'Unable to verify athlete pass.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="account-card">
      <h2>Venue pass verification</h2>
      <p>Validate a presenting athlete’s digital pass token against live subscription status and venue scope.</p>
      <form className="pass-verify-form" onSubmit={onVerify}>
        <div className="pass-verify-grid">
          {user.venueRoles.length > 0 && !user.isPlatformSuperadmin ? (
            <label>
              Venue
              <select value={venueSlug} onChange={(e) => setVenueSlug(e.target.value)} required>
                {user.venueRoles.map((assignment) => (
                  <option key={`${assignment.venueSlug}-${assignment.role}`} value={assignment.venueSlug}>
                    {assignment.venueSlug} ({assignment.role})
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <label>
              Venue slug
              <input
                type="text"
                value={venueSlug}
                onChange={(e) => setVenueSlug(e.target.value)}
                placeholder="e.g. mumbai-arena"
                required
                maxLength={50}
              />
            </label>
          )}
          <label>
            Athlete pass token
            <input
              type="text"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste or scan 40-character pass token"
              required
              maxLength={128}
              autoComplete="off"
            />
          </label>
        </div>
        <div className="pass-controls">
          <button type="submit" className="button" disabled={busy || !token.trim() || !venueSlug.trim()}>
            {busy ? 'Verifying…' : 'Verify pass'}
          </button>
        </div>
      </form>

      {error && (
        <p className="account-feedback is-error" role="alert">
          {error}
        </p>
      )}

      {result && (
        <div className="pass-verify-result" data-valid={result.valid} role="status">
          <strong>{result.valid ? 'Verified for entry' : 'Verification declined'}</strong>
          <p>{result.message}</p>
          {result.pass && (
            <p>
              {result.pass.athleteName} · {result.pass.plan.name} ({result.pass.plan.tier}) · Valid until{' '}
              {formatDate(result.pass.validUntil)} · Check-ins: {result.pass.verificationCount}
            </p>
          )}
        </div>
      )}
    </section>
  );
}

export default function AthletePassSection({ user }: { user: User }) {
  const { session, refresh } = useIdentity();
  const customer = isCustomer(user);
  const staff = user.isPlatformSuperadmin || user.venueRoles.length > 0;

  const [loading, setLoading] = useState(customer);
  const [loadError, setLoadError] = useState('');
  const [pass, setPass] = useState<AthletePassRecord | null>(null);
  const [subscriptions, setSubscriptions] = useState<SubscriptionRecord[]>([]);
  const [rotating, setRotating] = useState(false);
  const [copied, setCopied] = useState(false);
  const [actionMessage, setActionMessage] = useState('');
  const [actionError, setActionError] = useState('');
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    if (!customer) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setLoadError('');

    void Promise.all([
      getCurrentAthletePass(controller.signal),
      getSubscriptions(controller.signal),
    ])
      .then(([passState, subList]) => {
        if (controller.signal.aborted) return;
        setPass(passState.pass);
        setSubscriptions(subList.subscriptions);
        setLoading(false);
      })
      .catch((failure: unknown) => {
        if (controller.signal.aborted) return;
        if (
          failure instanceof PassApiError &&
          ['authentication_required', 'verification_required', 'customer_required'].includes(failure.code)
        ) {
          void refresh();
        }
        setLoadError(failure instanceof Error ? failure.message : 'Unable to load membership pass.');
        setLoading(false);
      });

    return () => controller.abort();
  }, [customer, refresh, reloadTick]);

  async function handleRotate() {
    if (!pass || rotating || !session?.csrfToken) return;
    setRotating(true);
    setActionError('');
    setActionMessage('');
    try {
      const updated = await rotateAthletePass(pass.reference, session.csrfToken);
      setPass(updated);
      setActionMessage('Pass code rotated. Your previous pass token was immediately revoked.');
    } catch (failure) {
      setActionError(failure instanceof Error ? failure.message : 'Unable to rotate pass code.');
    } finally {
      setRotating(false);
    }
  }

  async function handleCopyToken() {
    if (!pass) return;
    try {
      await navigator.clipboard.writeText(pass.token);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    } catch {
      setActionError('Clipboard access unavailable. Select and copy the verification token manually.');
    }
  }

  return (
    <div className="pass-workspace">
      {customer && <Link to="/account/progress">View private athlete progress</Link>}
      {customer && loading && <p role="status">Loading digital athlete pass…</p>}

      {customer && loadError && (
        <section className="account-card">
          <h2>Membership pass unavailable</h2>
          <p className="account-feedback is-error" role="alert">
            {loadError}
          </p>
          <button type="button" className="button button--ghost" onClick={() => setReloadTick((v) => v + 1)}>
            Retry
          </button>
        </section>
      )}

      {customer && !loading && !loadError && (
        <>
          {pass ? (
            <>
              <DepthPassCard pass={pass} timeZone={subscriptions.find((sub) => sub.reference === pass.subscriptionReference)?.timeZone} />

              <section className="account-card">
                <h2>Pass credential & controls</h2>
                <p>
                  Show the verification code to venue reception. Rotating generates a fresh token and
                  immediately invalidates the previous one.
                </p>
                <p>
                  <strong>Verification token:</strong>{' '}
                  <code>{pass.token}</code>
                </p>
                <div className="pass-controls">
                  <button type="button" className="button button--ghost" onClick={() => void handleCopyToken()}>
                    {copied ? 'Copied token' : 'Copy verification token'}
                  </button>
                  <button
                    type="button"
                    className="button"
                    disabled={rotating || !pass.isValid}
                    onClick={() => void handleRotate()}
                  >
                    {rotating ? 'Rotating code…' : 'Rotate pass code'}
                  </button>
                </div>
                {actionMessage && (
                  <p className="account-feedback is-success" role="status">
                    {actionMessage}
                  </p>
                )}
                {actionError && (
                  <p className="account-feedback is-error" role="alert">
                    {actionError}
                  </p>
                )}
              </section>
            </>
          ) : (
            <section className="account-card">
              <h2>No active athlete pass</h2>
              <p>
                Your pass becomes available when an eligible membership is active.
              </p>
              <Link className="button" to="/memberships">
                Explore membership plans <Icon name="arrow" />
              </Link>
              <p><Link to="/account/orders">Check membership orders and payments</Link></p>
            </section>
          )}

          <section className="account-card">
            <h2>Membership subscriptions</h2>
            {subscriptions.length === 0 ? (
              <p>No membership subscriptions recorded yet.</p>
            ) : (
              <div className="pass-subscription-list">
                {subscriptions.map((sub) => (
                  <div className="pass-subscription-row" key={sub.reference}>
                    <div>
                      <strong>{sub.plan.name}</strong> · {sub.plan.tier} ({sub.interval})
                      <p>
                        {sub.reference} · {formatDate(sub.startsAt, sub.timeZone)} – {formatDate(sub.endsAt, sub.timeZone)}
                      </p>
                    </div>
                    <div>
                      <span className="account-status">{sub.status}</span>{' '}
                      <strong>{formatMoney(sub.currency, sub.agreedAmountMinor)}</strong>
                      {sub.renewedToReference ? <p>Renewal already recorded</p>
                        : sub.status === 'active' || sub.status === 'expired' ? <p>
                          <Link to={membershipUrl(sub.plan.slug, sub.interval, sub.scope.venue?.slug)}>Review current plan options</Link>
                        </p> : null}
                      {sub.benefits.length > 0 && <details><summary>Benefits on this subscription</summary>
                        <BenefitList benefits={sub.benefits} />
                      </details>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}

      {staff && <StaffVerificationDesk user={user} />}
    </div>
  );
}
