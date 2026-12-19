import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { IdentityError, identityRequest, type Session } from './api';
import { configureAccess } from './authenticatedFetch';

type State = { session?: Session; loading: boolean; error?: string };
type Identity = State & {
  refresh: () => Promise<void>;
  accept: (session: Session) => void;
  post: <T>(path: string, body: object, method?: 'PATCH') => Promise<T>;
  signOut: () => Promise<void>;
};

const SessionContext = createContext<Identity | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>({ loading: true });
  const generation = useRef(0);
  const pending = useRef<Promise<Session> | null>(null);
  const refresh = useCallback(async () => {
    const request = ++generation.current;
    setState((current) => ({ ...current, loading: true, error: undefined }));
    try {
      pending.current ??= identityRequest<Session>('session/').finally(() => { pending.current = null; });
      const session = await pending.current;
      if (generation.current === request) {
        configureAccess(session.jwtActive ? session.user?.id : undefined, session.csrfToken, session.accessToken);
        setState({ session, loading: false });
      }
    } catch (error) {
      if (generation.current === request) setState({ loading: false, error: (error as Error).message });
    }
  }, []);
  useEffect(() => {
    void refresh();
    return () => { generation.current += 1; };
  }, [refresh]);

  const accept = (session: Session) => {
    generation.current += 1;
    configureAccess(session.jwtActive ? session.user?.id : undefined, session.csrfToken, session.accessToken);
    setState({ session, loading: false });
  };
  const csrf = state.session?.csrfToken;
  const post = useCallback(async <T,>(path: string, body: object, method?: 'PATCH'): Promise<T> => {
    if (!csrf) throw new IdentityError('Refresh your session and try again.');
    try {
      return await identityRequest<T>(path, { csrf, body, method });
    } catch (error) {
      if (error instanceof IdentityError && ['csrf_failed', 'authentication_required', 'verification_required', 'sign_out_required'].includes(error.code)) {
        void refresh();
      }
      throw error;
    }
  }, [csrf, refresh]);
  const signOut = async () => {
    await post('logout/', {});
    configureAccess();
    generation.current += 1;
    setState({ loading: true });
    await refresh();
  };
  return <SessionContext.Provider value={{ ...state, refresh, accept, post, signOut }}>{children}</SessionContext.Provider>;
}

export function useIdentity() {
  const value = useContext(SessionContext);
  if (!value) throw new Error('Session provider is required.');
  return value;
}
