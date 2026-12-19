import { useEffect, useRef, useState } from 'react';
import { googleButton } from './googleSdk';
import { useIdentity } from './Session';

export function GoogleAction({
  intent, disabled, receive,
}: {
  intent: 'sign_in' | 'verify_email' | 'link' | 'add_password';
  disabled: boolean;
  receive: (credential: string) => Promise<void>;
}) {
  const { session, post } = useIdentity();
  const clientId = session?.googleClientId;
  const container = useRef<HTMLDivElement>(null);
  const callback = useRef(receive);
  const request = useRef(post);
  const [attempt, setAttempt] = useState(0);
  const [status, setStatus] = useState('Preparing Google Sign-In…');
  const [retry, setRetry] = useState(false);
  useEffect(() => { callback.current = receive; request.current = post; }, [receive, post]);

  useEffect(() => {
    if (!clientId || !container.current) return;
    const host = container.current;
    let disposed = false;
    let used = false;
    let expiry: number | undefined;
    const reset = (message: string) => {
      host.replaceChildren();
      setStatus(message);
      setRetry(true);
    };
    void googleButton().then(async (sdk) => {
      if (disposed) return;
      const challenge = await request.current<{ nonce: string; expiresAt: string }>('google/challenge/', { intent });
      if (disposed) return;
      sdk.initialize({
        client_id: clientId, nonce: challenge.nonce, ux_mode: 'popup',
        callback: ({ credential }) => {
          if (disposed || used) return;
          used = true;
          window.clearTimeout(expiry);
          host.replaceChildren();
          setStatus('Verifying Google Sign-In…');
          void callback.current(credential).then(() => {
            if (!disposed) reset('');
          }).catch(() => {
            if (!disposed) reset('Google Sign-In could not be completed. Try again.');
          });
        },
      });
      sdk.renderButton(host, { theme: 'outline', size: 'large', text: 'continue_with', width: 248 });
      setStatus('');
      expiry = window.setTimeout(() => {
        used = true;
        reset('This Google sign-in attempt expired.');
      }, Math.max(0, Date.parse(challenge.expiresAt) - Date.now()));
    }).catch((error: Error) => {
      if (!disposed) reset(error.message);
    });
    return () => {
      disposed = true;
      window.clearTimeout(expiry);
      host.replaceChildren();
    };
  }, [attempt, clientId, intent]);

  if (!clientId) return <p className="auth-note">Google Sign-In is currently unavailable.</p>;
  return (
    <div className="auth-google" inert={disabled}>
      <div ref={container} />
      {status && <p className="auth-note" role="status">{status}</p>}
      {retry && <button className="button button--ghost" type="button" onClick={() => {
        setRetry(false);
        setStatus('Preparing Google Sign-In…');
        setAttempt((current) => current + 1);
      }}>Retry Google Sign-In</button>}
    </div>
  );
}
