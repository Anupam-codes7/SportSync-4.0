type State = { userId: number; csrf: string; token?: string };

const protectedPath = /^\/api\/v1\/(?:club-owner\/|club-review\/|reservations\/|subscriptions\/|passes\/|orders\/|sales\/|coaching\/(?:staff|me|training)\/|equipment\/(?:staff|me)\/|progress\/me\/|events\/(?:staff|me)\/|dashboard\/|analytics\/)/;
let state: State | undefined;
let pending: Promise<string | Response> | undefined;

export function configureAccess(userId?: number, csrf?: string, token?: string) {
  if (!userId || !csrf) {
    state = undefined;
    pending = undefined;
  } else if (!state || state.userId !== userId || token) {
    state = { userId, csrf, token };
    pending = undefined;
  } else {
    state.csrf = csrf;
  }
}

async function rotate(current: State): Promise<string | Response> {
  const refresh = () => fetch('/api/auth/token/refresh/', {
    method: 'POST',
    credentials: 'same-origin',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': current.csrf },
    body: '{}',
  });
  const exchange = async () => {
    let response = await refresh();
    // A different tab may have won the database lock and updated the shared cookie.
    if (response.status === 409 && current === state) response = await refresh();
    if (!response.ok) return response;
    const body: unknown = await response.json();
    if (body && typeof body === 'object' && 'accessToken' in body && typeof body.accessToken === 'string' && current === state) {
      current.token = body.accessToken;
      return current.token;
    }
    return new Response(null, { status: 401 });
  };
  return typeof navigator !== 'undefined' && navigator.locks
    ? navigator.locks.request('sportsync-refresh', exchange)
    : exchange();
}

function refreshAccess(current: State) {
  if (!pending) {
    const request = rotate(current).finally(() => {
      if (pending === request) pending = undefined;
    });
    pending = request;
  }
  return pending;
}

export async function authenticatedFetch(path: string, options?: RequestInit) {
  const current = state;
  if (!current || !protectedPath.test(path)) return fetch(path, options);
  const send = (token: string) => {
    const headers = new Headers(options?.headers);
    headers.set('Authorization', 'Bearer ' + token);
    return fetch(path, { ...options, headers });
  };
  const access = current.token ?? await refreshAccess(current);
  if (typeof access !== 'string') return access.clone();
  if (state !== current) return new Response(null, { status: 401 });
  const response = await send(access);
  if (response.status !== 401 || state !== current) return response;
  const data = await response.clone().json().catch(() => null);
  if (data?.code !== 'invalid_access') return response;
  const renewed = current.token && current.token !== access ? current.token : await refreshAccess(current);
  if (typeof renewed !== 'string') return renewed.clone();
  if (state !== current) return new Response(null, { status: 401 });
  return send(renewed);
}
