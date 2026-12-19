import { useEffect, useId, useLayoutEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { Brand } from '../components/Brand';
import { Icon } from '../components/Icon';
import { ThemeControl } from '../components/ThemeControl';
import { GoogleAction } from '../identity/GoogleAction';
import { useIdentity } from '../identity/Session';
import { IdentityError, safeReturn, type Session } from '../identity/api';
import './auth.css';

const screens = {
  '/login': { title: 'Sign in', description: 'Pick up where you left off.' },
  '/register': { title: 'Create your account', description: 'Verify your email first, then choose your password.' },
  '/verify-email': { title: 'Verify your email', description: 'Confirm your email to activate your SportSync account.' },
  '/forgot-password': { title: 'Reset your password', description: 'Enter your account email to request a password reset link.' },
  '/reset-password': { title: 'Choose a new password', description: 'Set a new password for your SportSync account.' },
} as const;

type Screen = keyof typeof screens;
type ErrorNotice = { message: string; fields?: Record<string, string[]> };

function VisualPanel() {
  return (
    <section className="auth-visual photo-surface" aria-label="SportSync training">
      <picture>
        <source media="(max-width: 850px)" srcSet="/media/velocity/football-foreground-small.webp" />
        <img src="/media/velocity/football-foreground.webp" alt="" decoding="async" />
      </picture>
      <svg className="auth-track" viewBox="0 0 600 650" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <path d="M-72 650 242 421Q342 348 421 260L656 2" />
        <path d="M-25 650 270 434Q370 361 449 273L692 6" />
        <path d="M25 650 298 447Q398 374 477 285L724 14" pathLength="1" />
        <path d="M76 650 326 460Q426 387 505 298L760 18" />
      </svg>
      <div className="auth-visual-text">
        <p className="auth-slogan"><span>Your next</span>{' '}<span>level starts</span>{' '}<span>here.</span></p>
        <p className="auth-brand-line">TRAIN. COMPETE. EXCEL.</p>
      </div>
      <span className="auth-photo-credit">Generated sports illustration</span>
    </section>
  );
}

function Field({
  label, name, error, type = 'text', autoComplete, required = true, defaultValue, guidance,
}: {
  label: string; name: string; error?: string[]; type?: string; autoComplete: string;
  required?: boolean; defaultValue?: string; guidance?: boolean;
}) {
  const id = useId();
  const [visible, setVisible] = useState(false);
  const [passwordLength, setPasswordLength] = useState(0);
  const password = type === 'password';
  const errorId = id + '-error';
  const hintId = id + '-hint';
  return (
    <div className="auth-field">
      <label htmlFor={id}>{label}</label>
      <div className="auth-input">
        <input
          id={id} name={name} type={password && visible ? 'text' : type} autoComplete={autoComplete}
          required={required} defaultValue={defaultValue} maxLength={password ? 512 : type === 'email' ? 254 : 150}
          autoCapitalize={password || type === 'email' ? 'none' : undefined}
          spellCheck={password || type === 'email' ? false : undefined}
          aria-invalid={error?.length ? true : undefined}
          aria-describedby={[error?.length ? errorId : '', guidance ? hintId : ''].filter(Boolean).join(' ') || undefined}
          onChange={guidance ? (event) => setPasswordLength(event.target.value.length) : undefined}
        />
        {password && <button type="button" aria-controls={id} onClick={() => setVisible((current) => !current)}>
          {visible ? 'Hide password' : 'Show password'}
        </button>}
      </div>
      {guidance && <p className="auth-note" id={hintId}>
        {passwordLength >= 8 ? 'Length met. ' : 'Use at least 8 characters. '}Avoid common or entirely numeric passwords.
      </p>}
      {error?.length ? <ul id={errorId} className="auth-field-errors">{error.map((message) => <li key={message}>{message}</li>)}</ul> : null}
    </div>
  );
}

function Submit({ children, busy, disabled }: { children: ReactNode; busy: boolean; disabled: boolean }) {
  return <button className="button auth-submit" type="submit" disabled={busy || disabled}>
    <span>{busy ? 'Please wait…' : children}</span><Icon name="arrow" />
  </button>;
}

function AuthForm({ screen }: { screen: Screen }) {
  const location = useLocation();
  const navigate = useNavigate();
  const { session, loading, error: sessionError, refresh, accept, post, signOut } = useIdentity();
  const [proof] = useState(() => {
    if (screen !== '/verify-email' && screen !== '/reset-password') return null;
    const fragment = new URLSearchParams(location.hash.slice(1));
    return { token: fragment.get('token'), uid: fragment.get('uid'), google: fragment.get('method') === 'google' };
  });
  const [notice, setNotice] = useState('');
  const [error, setError] = useState<ErrorNotice>();
  const [busy, setBusy] = useState(false);
  const [sentAddress, setSentAddress] = useState('');
  const [complete, setComplete] = useState(false);
  const lock = useRef(false);
  const alive = useRef(true);
  const heading = useRef<HTMLHeadingElement>(null);
  const feedback = useRef<HTMLDivElement>(null);
  const returnTo = safeReturn(new URLSearchParams(location.search).get('next'));
  const nextQuery = returnTo !== '/account' ? '?next=' + encodeURIComponent(returnTo) : '';
  const user = session?.user;
  const emailInput = sentAddress || (user?.status === 'pending_verification' ? user.email : undefined);

  useLayoutEffect(() => {
    if (proof && location.hash) window.history.replaceState(window.history.state, '', location.pathname + location.search);
    window.scrollTo(0, 0);
    heading.current?.focus({ preventScroll: true });
  }, [location.hash, location.pathname, location.search, proof]);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  useEffect(() => {
    if (error || notice) feedback.current?.focus();
  }, [error, notice]);

  const run = async (action: () => Promise<void>) => {
    if (lock.current || loading || !session) return;
    lock.current = true;
    setBusy(true);
    setError(undefined);
    setNotice('');
    try {
      await action();
    } catch (failure) {
      if (alive.current) setError({
        message: failure instanceof IdentityError ? failure.message : 'The request could not be completed. Try again.',
        fields: failure instanceof IdentityError ? failure.fields : undefined,
      });
    } finally {
      lock.current = false;
      if (alive.current) setBusy(false);
    }
  };

  const signIn = (result: Session) => {
    accept(result);
    if (alive.current) navigate(result.user?.emailVerified ? returnTo : '/verify-email' + nextQuery, { replace: true });
  };
  const googleSignIn = (credential: string) => run(async () => {
    if (proof?.google && proof.token) {
      signIn(await post<Session>('google/verify-email/', { token: proof.token, credential }));
      return;
    }
    const result = await post<Session | { status: 'verification_required' }>('google/sign-in/', { credential });
    if ('status' in result) {
      if (alive.current) setNotice(session?.emailDelivery === 'local_mailbox'
        ? 'Ask the local operator for the verification link, then open it and choose the same Google account.'
        : 'Check your inbox for a verification link. Open it and choose the same Google account.');
    } else signIn(result);
  });

  const submit = (action: (values: FormData) => Promise<void>) => (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    void run(() => action(values));
  };
  const requestMail = (path: string) => submit(async (fields) => {
    const email = String(fields.get('email')).trim();
    const endpoint = path === 'register/' && email.toLowerCase() === sentAddress.toLowerCase() ? 'email/resend/' : path;
    await post(endpoint, { email });
    if (!alive.current) return;
    setSentAddress(email);
    setNotice(session?.emailDelivery === 'local_mailbox'
      ? 'This local preview saves eligible messages to the development mailbox. Ask the local operator for your link.'
      : path === 'password/forgot/'
      ? 'If the address is eligible, we’ll send a password reset link.'
      : 'If the address is eligible, we’ll send a verification link. Check your inbox.');
  });
  const finish = async () => {
    if (user) await refresh();
    if (alive.current) {
      setComplete(true);
      setNotice(screen === '/reset-password' ? 'Your password has been updated.' : 'Your email has been verified.');
    }
  };
  const signOutHere = () => run(signOut);
  const disabled = loading || !session;
  const routeLink = (path: string, label: string) => <Link to={path + nextQuery}>{label}</Link>;
  const emailField = <Field label="Email address" name="email" type="email" autoComplete="email" defaultValue={emailInput} error={error?.fields?.email} />;
  const verifyContent = proof?.token ? (
    proof.google ? (
      user ? <button className="button button--ghost" type="button" disabled={busy || disabled} onClick={() => void signOutHere()}>Sign out to verify with Google</button>
        : <GoogleAction intent="verify_email" receive={googleSignIn} disabled={busy || disabled} />
    ) : (
      <form className="auth-form" onSubmit={submit(async (fields) => {
        await post('email/verify/', {
          token: proof.token, password: fields.get('password'),
          firstName: fields.get('firstName') ?? '', lastName: fields.get('lastName') ?? '',
        });
        await finish();
      })}>
        {!user && <div className="auth-names">
          <Field label="First name (optional)" name="firstName" autoComplete="given-name" required={false} error={error?.fields?.firstName} />
          <Field label="Last name (optional)" name="lastName" autoComplete="family-name" required={false} error={error?.fields?.lastName} />
        </div>}
        <Field label="Password" name="password" type="password" autoComplete={user ? 'current-password' : 'new-password'} error={error?.fields?.password} guidance={!user} />
        <Submit busy={busy} disabled={disabled}>Verify email</Submit>
      </form>
    )
  ) : null;

  if (user && (screen === '/login' || screen === '/register')) {
    return <Navigate to={user.emailVerified ? returnTo : '/verify-email' + nextQuery} replace />;
  }

  const content = screens[screen];
  return (
    <div className="auth-frame">
      <a className="skip-link" href="#auth-form-panel">Skip to content</a>
      <header className="auth-header">
        <Brand variant="navigation" homeLink />
        <div><Link className="auth-back" to="/sports"><span>Explore </span>Sports <Icon name="diagonal" /></Link><ThemeControl /></div>
      </header>
      <main className="auth-shell">
        <VisualPanel />
        <section className="auth-panel" id="auth-form-panel" tabIndex={-1}>
          <div className="auth-panel-inner">
            <div className="auth-heading">
              <h1 ref={heading} tabIndex={-1}>{content.title}</h1>
              <p>{screen === '/verify-email' && proof?.token
                ? proof.google ? 'Continue with the Google account that requested this link.' : 'New to SportSync? Choose a password. If you already have one, enter your current password.'
                : content.description}</p>
            </div>
            {loading && <p role="status" className="sr-only">Checking your session…</p>}
            {session?.emailDelivery === 'local_mailbox' && ['/register', '/verify-email', '/forgot-password'].includes(screen) &&
              <p className="auth-note">Local preview · Verification and recovery links go to the development mailbox.</p>}
            {sessionError && <div className="auth-feedback">
              <p role="alert">{sessionError}</p>
              <button type="button" className="button button--ghost" onClick={() => void refresh()}>Retry session check</button>
            </div>}
            {(error || notice) && <div className={'auth-feedback' + (error ? ' auth-feedback--error' : ' auth-feedback--success')}
              tabIndex={-1} ref={feedback} role={error ? 'alert' : 'status'}>
              <p>{error?.message ?? notice}</p>
              {error?.fields && <ul>{Object.entries(error.fields).map(([field, messages]) => (
                <li key={field}>{messages.join(' ')}</li>
              ))}</ul>}
            </div>}
            {complete ? (
              <p className="auth-switch">{user ? routeLink('/account', 'Continue to account') : routeLink('/login', 'Continue to sign in')}</p>
            ) : (
              <>
                {screen === '/login' && <>
                  <form className="auth-form" onSubmit={submit(async (fields) => {
                    signIn(await post<Session>('login/', { email: fields.get('email'), password: fields.get('password') }));
                  })}>
                    {emailField}
                    <Field label="Password" name="password" type="password" autoComplete="current-password" error={error?.fields?.password} />
                    <p className="auth-recovery">{routeLink('/forgot-password', 'Forgot password?')}</p>
                    <Submit busy={busy} disabled={disabled}>Sign in</Submit>
                  </form>
                  <p className="auth-switch">New to SportSync? {routeLink('/register', 'Create an account')}</p>
                </>}
                {screen === '/register' && <>
                  <nav className="registration-paths" aria-label="Registration paths">
                    <section><h2>I want to play.</h2><p>Discover sports, book arenas, train with coaches and join sporting events.</p>
                      <a className="text-link" href="#athlete-signup">Join as an athlete</a></section>
                    <section><h2>I run a sports club.</h2><p>List facilities, manage reservations and grow your sporting community.</p>
                      <Link className="text-link" to="/club-owner">Register your club</Link></section>
                  </nav>
                  <form className="auth-form" id="athlete-signup" tabIndex={-1} onSubmit={requestMail('register/')}>
                    {emailField}
                    <Submit busy={busy} disabled={disabled}>Send verification link</Submit>
                  </form>
                  <p className="auth-switch">Already have an account? {routeLink('/login', 'Sign in')}</p>
                </>}
                {(screen === '/login' || screen === '/register') && (
                  <div className="auth-provider"><span>Or</span>{session
                    ? <GoogleAction intent="sign_in" receive={googleSignIn} disabled={busy || disabled} />
                    : <div className="auth-google" />}</div>
                )}
                {screen === '/verify-email' && <>
                  {verifyContent}
                  {!proof?.google && (!proof?.token || error?.message) && <form className="auth-form" onSubmit={requestMail('email/resend/')}>
                    {emailField}
                    <Submit busy={busy} disabled={disabled}>Resend verification link</Submit>
                  </form>}
                  <p className="auth-switch">{user
                    ? <button className="auth-text-button" type="button" disabled={busy || disabled} onClick={() => void signOutHere()}>Sign out</button>
                    : routeLink('/login', 'Back to sign in')}</p>
                </>}
                {screen === '/forgot-password' && <>
                  <form className="auth-form" onSubmit={requestMail('password/forgot/')}>
                    {emailField}
                    <Submit busy={busy} disabled={disabled}>Send reset link</Submit>
                  </form>
                  <p className="auth-switch">{routeLink('/login', 'Back to sign in')}</p>
                </>}
                {screen === '/reset-password' && <>
                  {proof?.token && proof.uid ? <form className="auth-form" onSubmit={submit(async (fields) => {
                    await post('password/reset/', { uid: proof.uid, token: proof.token, newPassword: fields.get('newPassword') });
                    await finish();
                  })}>
                    <Field label="New password" name="newPassword" type="password" autoComplete="new-password" error={error?.fields?.newPassword} guidance />
                    <Submit busy={busy} disabled={disabled}>Update password</Submit>
                  </form> : <p className="auth-note">Open the reset link from your email, or request a new one.</p>}
                  <p className="auth-switch">{routeLink('/forgot-password', 'Request a new reset link')}</p>
                </>}
              </>
            )}
          </div>
        </section>
      </main>
    </div>
  );
}

export default function AuthExperience() {
  const location = useLocation();
  const screen = location.pathname.toLowerCase().replace(/\/+$/, '') as Screen;
  return <AuthForm key={location.key + location.hash} screen={screen} />;
}
