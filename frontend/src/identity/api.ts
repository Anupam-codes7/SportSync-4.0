export type User = {
  id: number;
  email: string;
  firstName: string;
  lastName: string;
  emailVerified: boolean;
  status: 'active' | 'pending_verification';
  venueRoles: { venueSlug: string; role: string }[];
  isPlatformSuperadmin: boolean;
  googleLinked: boolean;
  canActAsAthlete?: boolean;
  hasClubWorkspace?: boolean;
};

export type Session = { user: User | null; csrfToken: string; googleClientId: string | null;
  emailDelivery?: 'local_mailbox' | 'email'; jwtActive?: boolean; accessToken?: string };

export class IdentityError extends Error {
  constructor(message: string, readonly code = 'unavailable', readonly fields: Record<string, string[]> = {}) {
    super(message);
  }
}

function isObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function isUser(value: unknown): value is User {
  return isObject(value) && Number.isSafeInteger(value.id)
    && typeof value.email === 'string' && typeof value.firstName === 'string' && typeof value.lastName === 'string'
    && typeof value.emailVerified === 'boolean' && typeof value.isPlatformSuperadmin === 'boolean'
    && typeof value.googleLinked === 'boolean' && ['active', 'pending_verification'].includes(String(value.status))
    && Array.isArray(value.venueRoles) && value.venueRoles.every((role) =>
      isObject(role) && typeof role.venueSlug === 'string' && typeof role.role === 'string');
}

function validResponse(path: string, status: number, data: unknown): boolean {
  if (status === 202) {
    return path === 'google/sign-in/' ? isObject(data) && data.status === 'verification_required' : data === undefined;
  }
  if (!isObject(data)) return false;
  if (path === 'profile/') return isUser(data.user);
  if (path === 'google/challenge/') {
    return typeof data.nonce === 'string' && Boolean(data.nonce)
      && typeof data.expiresAt === 'string' && Number.isFinite(Date.parse(data.expiresAt));
  }
  if (['session/', 'login/', 'google/sign-in/', 'google/verify-email/'].includes(path)) {
    return (isUser(data.user) || (path === 'session/' && data.user === null))
      && typeof data.csrfToken === 'string' && Boolean(data.csrfToken)
      && (data.jwtActive === undefined || typeof data.jwtActive === 'boolean')
      && (data.accessToken === undefined || typeof data.accessToken === 'string')
      && (typeof data.googleClientId === 'string' || data.googleClientId === null);
  }
  return true;
}

export async function identityRequest<T>(path: string, options?: { csrf: string; body: object; method?: 'PATCH' }): Promise<T> {
  let response: Response;
  try {
    response = await fetch('/api/v1/auth/' + path, {
      credentials: 'same-origin',
      ...(options && {
        method: options.method ?? 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': options.csrf },
        body: JSON.stringify(options.body),
      }),
    });
  } catch {
    throw new IdentityError('Account services are temporarily unavailable. Try again.');
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => undefined);
  if (response.ok && validResponse(path, response.status, data)) return data as T;
  if (!response.ok && isObject(data) && typeof data.code === 'string' && typeof data.message === 'string') {
    if (data.code === 'mfa_required') window.location.assign('/api/v1/auth/mfa/');
    const fields = isObject(data.fields) ? Object.fromEntries(Object.entries(data.fields).filter(
      (entry): entry is [string, string[]] => Array.isArray(entry[1])
        && entry[1].every((message) => typeof message === 'string'),
    )) : {};
    throw new IdentityError(data.message, data.code, fields);
  }
  throw new IdentityError('Account services are temporarily unavailable. Try again.');
}

export function safeReturn(value: string | null): string {
  if (!value || !/^\/(?![\/\\])/.test(value)) return '/account';
  try {
    const url = new URL(value, 'https://sportsync.invalid');
    if (url.origin !== 'https://sportsync.invalid') return '/account';
    if (url.pathname === '/') return url.hash === '#track' ? '/#track' : '/';
    if (url.pathname === '/staff/analytics') return url.pathname + url.search;
    if (/^\/(?:club-owner(?:\/(?:applications\/)?[a-z0-9-]+)?|clubs(?:\/[a-z0-9-]+)?|for-clubs|club-review(?:\/[0-9a-f-]+)?)$/.test(url.pathname)) return url.pathname;
    if (/^\/sports(?:\/[a-z0-9_-]+)?$/.test(url.pathname)) return url.pathname + url.search;
    const coachingReference = '[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}';
    if (new RegExp(`^/(?:equipment|events)(?:/${coachingReference})?$`).test(url.pathname)
      || ['/account/equipment', '/staff/equipment', '/account/progress', '/account/achievements',
        '/account/events', '/staff/events'].includes(url.pathname)) return url.pathname + url.search;
    if (new RegExp(`^/(?:coaches|programmes)(?:/${coachingReference})?$`).test(url.pathname)
      || new RegExp(`^/staff/coaching(?:/(?:coaches|programmes)(?:/(?:new|${coachingReference}))?)?$`).test(url.pathname)
      || new RegExp(`^/(?:training/sessions|staff/coaching/enrolments|account/coaching/rosters|account/training)/${coachingReference}$`).test(url.pathname)
      || new RegExp(`^/(?:staff/coaching/(?:check-in|attendance)|account/coaching/attendance)(?:/${coachingReference})?$`).test(url.pathname)
      || ['/account/coaching', '/account/training', '/account/training/attendance', '/staff/coaching/schedule'].includes(url.pathname)) return url.pathname + url.search;
    if (/^\/memberships(?:\/[a-z0-9-]+)?$/.test(url.pathname)) {
      return url.pathname + url.search + (url.hash === '#membership-comparison' ? url.hash : '');
    }
    if (/^\/memberships\/[a-z0-9-]+\/checkout$/.test(url.pathname) ||
        /^\/account\/orders(?:\/ORD-[0-9A-F]{30}(?:\/documents|\/adjustments\/ADJ-[0-9A-F]{30})?)?$/.test(url.pathname) ||
        /^\/commerce(?:\/(?:leads\/LEAD-[0-9A-F]{30}|payments\/PAY-[0-9A-F]{30}|refunds\/RFN-[0-9A-F]{30}|reconciliations\/REC-[0-9A-F]{30}|orders\/ORD-[0-9A-F]{30}(?:\/documents|\/adjustments\/ADJ-[0-9A-F]{30})?))?$/.test(url.pathname)) {
      return url.pathname + url.search;
    }
    if (/^\/venues\/[a-z0-9_-]+\/facilities\/[a-z0-9_-]+\/book$/.test(url.pathname)) {
      const day = url.searchParams.get('date');
      return url.pathname + (day && /^\d{4}-\d{2}-\d{2}$/.test(day) ? '?date=' + day : '');
    }
    if (url.pathname === '/account') {
      const section = url.searchParams.get('section') ?? '';
      if (['reservations', 'memberships', 'profile', 'security', 'settings'].includes(section)) {
        const period = url.searchParams.get('period');
        return '/account?section=' + section + (section === 'reservations' && (period === 'upcoming' || period === 'past') ? '&period=' + period : '');
      }
      const context = new URLSearchParams();
      const role = url.searchParams.get('role') ?? '';
      const venue = url.searchParams.get('venue') ?? '';
      if (['customer', 'coach', 'receptionist', 'sales_executive', 'admin', 'platform'].includes(role)) context.set('role', role);
      if (/^[a-z0-9_-]{1,80}$/.test(venue)) context.set('venue', venue);
      if (role === 'platform' && url.searchParams.get('staff') === '1') context.set('staff', '1');
      return context.size ? '/account?' + context : '/account';
    }
    if (/^\/account\/reservations\/SS-[0-9A-F]{32}$/.test(url.pathname)) return url.pathname;
    if (/^\/(?:facilities|venues(?:\/[a-z0-9_-]+(?:\/facilities\/[a-z0-9_-]+)?)?)$/.test(url.pathname)) {
      return url.pathname + url.search + (url.hash === '#availability' && url.pathname.includes('/facilities/') ? url.hash : '');
    }
  } catch {
    // Ignore malformed return paths.
  }
  return '/account';
}
