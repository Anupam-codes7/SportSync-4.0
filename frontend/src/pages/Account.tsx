import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link, Navigate, useLocation, useSearchParams } from 'react-router-dom';
import { Brand } from '../components/Brand';
import { Icon } from '../components/Icon';
import { ThemeControl } from '../components/ThemeControl';
import { GoogleAction } from '../identity/GoogleAction';
import { useIdentity } from '../identity/Session';
import { IdentityError, identityRequest, type User } from '../identity/api';
import { authPath } from '../reservations/api';
import OperationalDashboard from './OperationalDashboard';
import './account.css';

const History = lazy(() => import('../reservations/History'));
const AthletePassSection = lazy(() => import('../memberships/AthletePassSection'));
const sections = [
  ['overview', 'Overview'], ['memberships', 'Memberships'], ['reservations', 'My reservations'], ['profile', 'Profile'], ['security', 'Security'], ['settings', 'Settings'],
] as const;
const roleNames: Record<string, string> = { coach: 'Coach', sales_executive: 'Sales executive', receptionist: 'Receptionist', admin: 'Venue admin' };
type Action = 'link' | 'unlink' | 'add';

function Card({ title, children }: { title: string; children: ReactNode }) {
  return <section className="account-card" onPointerMove={(event) => {
    if (event.pointerType !== 'mouse' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const card = event.currentTarget;
    const bounds = card.getBoundingClientRect();
    card.style.setProperty('--card-x', `${event.clientX - bounds.left}px`);
    card.style.setProperty('--card-y', `${event.clientY - bounds.top}px`);
  }}><h2>{title}</h2>{children}</section>;
}

function Feedback({ error, message }: { error?: string; message?: string }) {
  const target = useRef<HTMLParagraphElement>(null);
  useEffect(() => { if (error || message) target.current?.focus(); }, [error, message]);
  return error || message ? <p ref={target} tabIndex={-1} className={'account-feedback ' + (error ? 'is-error' : 'is-success')}
    role={error ? 'alert' : 'status'}>{error || message}</p> : null;
}

function useAction() {
  const lock = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<IdentityError>();
  const [message, setMessage] = useState('');
  const run = async (work: () => Promise<void>) => {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError(undefined);
    setMessage('');
    try { await work(); } catch (failure) {
      setError(failure instanceof IdentityError ? failure : new IdentityError('Account services are temporarily unavailable.'));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  };
  return { run, busy, error, message, setMessage };
}

function Profile({ user, update }: { user: User; update: (user: User) => void }) {
  const { post, loading } = useIdentity();
  const action = useAction();
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    void action.run(async () => {
      const result = await post<{ user: User }>('profile/', {
        firstName: fields.get('firstName'), lastName: fields.get('lastName'),
      }, 'PATCH');
      update(result.user);
      action.setMessage('Profile updated.');
    });
  }
  return <Card title="Personal details">
    <Feedback error={action.error?.message} message={action.message} />
    <form className="account-form" onSubmit={save}>
      {(['firstName', 'lastName'] as const).map((name) => {
        const errors = action.error?.fields[name];
        return <label key={name}>{name === 'firstName' ? 'First name' : 'Last name'}
          <input key={user[name]} name={name} defaultValue={user[name]} maxLength={150}
            autoComplete={name === 'firstName' ? 'given-name' : 'family-name'}
            aria-invalid={Boolean(errors?.length)} aria-describedby={errors?.length ? name + '-error' : undefined} />
          {errors?.length ? <span id={name + '-error'} className="account-field-error">{errors.join(' ')}</span> : null}
        </label>;
      })}
      <div><span className="account-label">Email address</span><p>{user.email}</p></div>
      <button className="button" disabled={action.busy || loading}>{action.busy ? 'Saving…' : 'Save profile'}</button>
    </form>
  </Card>;
}

function Security({ user, mailbox, clearMailbox }: { user: User; mailbox: string; clearMailbox: () => void }) {
  const { session, post, refresh, loading } = useIdentity();
  const task = useAction();
  const [choice, setChoice] = useState<Action>();
  const [confirmed, setConfirmed] = useState(false);
  const privileged = user.isPlatformSuperadmin || user.venueRoles.length > 0;
  const disabled = task.busy || loading;
  const reauthenticate = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const password = new FormData(form).get('password');
    form.reset();
    void task.run(async () => {
      await post('reauthenticate/', { password });
      if (choice === 'unlink') {
        await post('google/unlink/', {});
        setChoice(undefined);
        await refresh();
        task.setMessage('Google account disconnected.');
      } else setConfirmed(true);
    });
  };
  const receive = (credential: string) => task.run(async () => {
    try {
      if (choice === 'link') {
        await post('google/link/', { credential, confirm: true });
        setChoice(undefined);
        setConfirmed(false);
        await refresh();
        task.setMessage('Google account connected.');
      } else {
        await post('password/add/start/', { credential });
        setChoice(undefined);
        task.setMessage('Check your inbox for a password setup link.');
      }
    } catch (error) {
      if (error instanceof IdentityError && error.code === 'fresh_proof_required') setConfirmed(false);
      throw error;
    }
  });
  const complete = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const newPassword = new FormData(form).get('newPassword');
    form.reset();
    void task.run(async () => {
      await post('password/add/complete/', { token: mailbox, newPassword });
      clearMailbox();
      await refresh();
      task.setMessage('Password added. You can now sign in with email and password.');
    });
  };
  return <Card title="Sign-in methods">
    <p><span className="account-status">{user.googleLinked ? 'Google connected' : 'Google disconnected'}</span></p>
    <Feedback error={task.error?.message} message={task.message} />
    {privileged ? <p>Google account management is unavailable for privileged accounts.</p> : mailbox ? (
      <form className="account-form" onSubmit={complete}>
        <p>Use the mailbox link to add a password to your signed-in account.</p>
        <label>New password<input name="newPassword" type="password" required minLength={8} maxLength={512} autoComplete="new-password" /></label>
        <p>Use at least eight characters and avoid common passwords.</p>
        {task.error?.fields.newPassword?.map((error) => <p className="account-field-error" key={error}>{error}</p>)}
        <button className="button" disabled={disabled}>Add password</button>
        <button className="button button--ghost" type="button" disabled={disabled} onClick={clearMailbox}>Cancel</button>
      </form>
    ) : choice ? <div className="account-stack">
      {choice === 'link' && <p>Confirm your current password, then choose the Google account you want to connect.</p>}
      {choice === 'unlink' && <p>Disconnect Google only when you can sign in with your email and password.</p>}
      {choice === 'add' && <p>For accounts that use Google only, confirm Google to receive a one-time password setup link.</p>}
      {choice === 'add' || confirmed ? <GoogleAction intent={choice === 'add' ? 'add_password' : 'link'} disabled={disabled} receive={receive} /> : (
        <form className="account-form" onSubmit={reauthenticate}>
          <label>Current password<input name="password" type="password" required maxLength={512} autoComplete="current-password" /></label>
          <button className="button" disabled={disabled}>{choice === 'unlink' ? 'Confirm and disconnect Google' : 'Confirm password'}</button>
        </form>
      )}
      <button type="button" className="button button--ghost" disabled={disabled} onClick={() => {
        setChoice(undefined);
        setConfirmed(false);
      }}>Cancel</button>
    </div> : <div className="account-stack">
      {!session?.googleClientId && <p>Google sign-in is unavailable in this runtime.</p>}
      {user.googleLinked ? <div className="account-actions">
        <button className="button button--ghost" disabled={disabled} onClick={() => setChoice('unlink')}>Disconnect Google</button>
        <button className="button button--ghost" disabled={disabled || !session?.googleClientId} onClick={() => setChoice('add')}>Set up a password</button>
      </div> : <button className="button button--ghost" disabled={disabled || !session?.googleClientId} onClick={() => setChoice('link')}>Connect Google</button>}
    </div>}
  </Card>;
}

export default function Account() {
  const { session, loading, error: sessionError, refresh, signOut } = useIdentity();
  const location = useLocation();
  const [params] = useSearchParams();
  const [mailbox, setMailbox] = useState<string | null>(null);
  const [profile, setProfile] = useState<User>();
  const [profileError, setProfileError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const user = session?.user;
  const userId = user?.id;
  const verified = user?.emailVerified;
  const googleLinked = user?.googleLinked;
  const heading = useRef<HTMLHeadingElement>(null);
  const signout = useAction();
  const section = sections.find(([key]) => key === params.get('section'))?.[0] ?? (mailbox !== null ? 'security' : 'overview');

  useLayoutEffect(() => {
    if (!location.hash.startsWith('#passwordToken=')) return;
    setMailbox(new URLSearchParams(location.hash.slice(1)).get('passwordToken') ?? '');
    window.history.replaceState(window.history.state, '', location.pathname + location.search);
  }, [location.hash, location.pathname, location.search]);
  useEffect(() => { heading.current?.focus({ preventScroll: true }); }, [section, profile?.id]);
  useEffect(() => {
    if (!userId || !verified) return;
    let active = true;
    setProfileError('');
    void identityRequest<{ user: User }>('profile/').then((result) => {
      if (active) setProfile(result.user);
    }).catch((error: IdentityError) => {
      if (!active) return;
      setProfile(undefined);
      setProfileError(error.message);
      if (error.code === 'authentication_required' || error.code === 'verification_required') void refresh();
    });
    return () => { active = false; };
  }, [userId, verified, googleLinked, refresh, attempt]);

  const next = '/account' + location.search;
  if (!loading && session && !user && !mailbox) return <Navigate to={authPath('login', next)} replace />;
  if (!loading && user && !user.emailVerified) return <Navigate to={section === 'reservations' ? authPath('verify-email', next) : '/verify-email'} replace />;
  const current = profile?.id === user?.id ? profile : undefined;
  return <div className="account-page">
    <a className="skip-link" href="#account-main">Skip to account content</a>
    <header className="account-header wrap"><Brand variant="navigation" homeLink />
      <Link to="/sports">Explore sports <Icon name="diagonal" /></Link>
      <ThemeControl />
    </header>
    <div className="account-layout wrap">
      {user && <aside className="account-sidebar">
        <p className="account-nav-title">My SportSync</p>
        <nav aria-label="Account navigation">
          {sections.map(([key, label]) => <Link key={key} to={key === 'overview' ? '/account?section=overview' : '/account?section=' + key}
            aria-current={section === key ? 'page' : undefined}>{label}</Link>)}
          {user.emailVerified && <Link to="/club-owner">{user.hasClubWorkspace ? 'Club management' : 'Club applications'}</Link>}
          {user.isPlatformSuperadmin && <Link to="/club-review">Review clubs</Link>}
        </nav>
      </aside>}
      <main id="account-main" className="account-main" tabIndex={-1} aria-busy={loading || (Boolean(user) && !current && !profileError)}>
        <header className="account-hero">
          <svg viewBox="0 0 520 170" preserveAspectRatio="xMaxYMid slice" aria-hidden="true">
            <path d="M178 192 365 15Q402-21 478-21M210 192 397 15Q434-21 510-21M242 192 429 15Q466-21 542-21" />
          </svg>
          <h1 ref={heading} tabIndex={-1}>
            {section === 'overview' ? current?.firstName.trim() ? `Welcome, ${current.firstName.trim()}` : 'Your account'
              : sections.find(([key]) => key === section)?.[1]}
          </h1>
          {user && <p>{section === 'overview' ? 'Your SportSync activity and workspaces.' : user.email}</p>}
        </header>
        {(loading || (user && !current && !profileError)) && <p role="status">Loading account…</p>}
        {!user && session && mailbox && <Card title="Sign in to add a password">
          <p>Sign in to the account that requested this link, then reopen the link from your email.</p>
          <Link className="button" to="/login?next=%2Faccount">Sign in</Link>
        </Card>}
        {(sessionError || profileError) && <Card title="Account unavailable">
          <Feedback error={sessionError || profileError} />
          <button className="button button--ghost" onClick={() => {
            if (sessionError) void refresh();
            else setAttempt((value) => value + 1);
          }}>Retry</button>
        </Card>}
        {current && <div key={section} className="account-grid">
          {section === 'overview' && <>
            <OperationalDashboard key={current.id} owner={current.id} />
            <section className="identity-settings" aria-labelledby="account-details-title">
              <h2 id="account-details-title">Account details</h2>
              <Card title="Account overview">
                <p><span className="account-status">Email verified</span></p>
                <p>{current.email}</p><Link to="/account?section=profile">Edit profile</Link>
              </Card>
              <Card title="Account security"><p>Google {current.googleLinked ? 'connected' : 'disconnected'}</p>
                <Link to="/account?section=security">Manage sign-in methods</Link>
              </Card>
              <Card title="Venue access">
                {current.venueRoles.length ? <ul>{current.venueRoles.map(({ venueSlug, role }) =>
                  <li key={venueSlug + role}>{roleNames[role] ?? role} · {venueSlug}</li>)}</ul> : <p>No venue roles assigned.</p>}
                {current.isPlatformSuperadmin && <p>Platform superadmin access</p>}
              </Card>
            </section>
          </>}
          {section === 'memberships' && <Suspense fallback={<p role="status">Loading memberships…</p>}><AthletePassSection user={current} /></Suspense>}
          {section === 'reservations' && <Suspense fallback={<p role="status">Loading reservations…</p>}><History user={current} /></Suspense>}
          {section === 'profile' && <Profile user={current} update={setProfile} />}
          {section === 'security' && <Security user={current} mailbox={mailbox ?? ''} clearMailbox={() => setMailbox('')} />}
          {section === 'settings' && <Card title="Appearance"><p>Choose a theme for this browser.</p><ThemeControl /></Card>}
        </div>}
        {user && <div className="account-session">
          <Feedback error={signout.error?.message} />
          <button type="button" className="button button--ghost" disabled={loading || signout.busy}
            onClick={() => void signout.run(signOut)}>{signout.busy ? 'Signing out…' : 'Sign out'}</button>
        </div>}
      </main>
    </div>
  </div>;
}
