import { useEffect, useRef, useState } from 'react';
import { googleButton } from '../identity/googleSdk';

interface Session {
  csrfToken: string;
  googleClientId: string | null;
  user: { googleLinked: boolean } | null;
}

const api = '/api/v1/auth/';
async function send<T>(path: string, csrfToken: string, body: object): Promise<T> {
  const response = await fetch(api + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
    body: JSON.stringify(body),
  });
  if (response.status === 204) return undefined as T;
  const data = await response.json();
  if (!response.ok) throw new Error(data.message ?? 'The request failed.');
  return data as T;
}

function mailboxToken() {
  const fragment = new URLSearchParams(window.location.hash.slice(1));
  return fragment.get('method') === 'google' ? fragment.get('token') : null;
}

export default function GoogleSignInLab() {
  const [token, setToken] = useState(mailboxToken);
  const [session, setSession] = useState<Session>();
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [buttonReady, setButtonReady] = useState(false);
  const button = useRef<HTMLDivElement>(null);
  const active = useRef(false);

  useEffect(() => {
    active.current = true;
    const controller = new AbortController();
    if (token) window.history.replaceState(window.history.state, '', window.location.pathname);
    void fetch(api + 'session/', { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error('Account services are unavailable.');
        return response.json() as Promise<Session>;
      })
      .then(setSession)
      .catch(() => {
        if (!controller.signal.aborted) setMessage('Account services are unavailable.');
      });
    return () => {
      active.current = false;
      controller.abort();
    };
  }, [token]);

  const prepare = async () => {
    if (!session?.googleClientId || !button.current) return;
    const { googleClientId, csrfToken } = session;
    setBusy(true);
    setMessage('');
    setButtonReady(false);
    button.current.replaceChildren();
    try {
      const sdk = await googleButton();
      const challenge = await send<{ nonce: string }>('google/challenge/', csrfToken, {
        intent: token ? 'verify_email' : 'sign_in',
      });
      if (!active.current || !button.current) return;
      sdk.initialize({
        client_id: googleClientId,
        nonce: challenge.nonce,
        ux_mode: 'popup',
        callback: ({ credential }) => {
          if (!active.current) return;
          button.current?.replaceChildren();
          setButtonReady(false);
          setBusy(true);
          const path = token ? 'google/verify-email/' : 'google/sign-in/';
          void send<Session | { status: 'verification_required' }>(
            path, csrfToken, token ? { token, credential } : { credential },
          ).then((result) => {
            if (!active.current) return;
            if ('status' in result) {
              setMessage('Open the verification link in the local mail file and continue with the same Google account.');
            } else {
              setSession(result);
              setToken(null);
              setMessage('Google Sign-In succeeded.');
            }
          }).catch((error: Error) => {
            if (active.current) setMessage(error.message);
          }).finally(() => {
            if (active.current) setBusy(false);
          });
        },
      });
      sdk.renderButton(button.current, { theme: 'outline', size: 'large' });
      setButtonReady(true);
    } catch (error) {
      if (active.current) setMessage(error instanceof Error ? error.message : 'Google Sign-In is unavailable.');
    } finally {
      if (active.current) setBusy(false);
    }
  };

  const signOut = async () => {
    if (!session) return;
    setBusy(true);
    try {
      await send('logout/', session.csrfToken, {});
      window.location.reload();
    } catch {
      setMessage('Could not sign out.');
      setBusy(false);
    }
  };

  return (
    <section className="wrap empty-page">
      <h1>Google Sign-In lab</h1>
      {session && !session.googleClientId && <p>Configure the development Google client and open this lab on localhost.</p>}
      {session?.user && (
        <button className="button" type="button" disabled={busy} onClick={() => void signOut()}>Sign out</button>
      )}
      {session?.googleClientId && !session.user && (
        <button className="button" type="button" disabled={busy} onClick={() => void prepare()}>
          {buttonReady ? 'Get a new Google button' : token ? 'Prepare Google email verification' : 'Prepare Google Sign-In'}
        </button>
      )}
      <div ref={button} />
      <p role="status">{message || (busy ? 'Working…' : '')}</p>
    </section>
  );
}
