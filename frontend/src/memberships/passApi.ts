import { authenticatedFetch } from '../identity/authenticatedFetch';
import { PublicRequestError } from '../catalogue/useRequest';
import type { Benefit } from './data';

export type ScopeSummary =
  | { type: 'global'; venue: null }
  | { type: 'venue'; venue: { slug: string; name: string } };

export type SubscriptionRecord = {
  reference: string;
  status: 'scheduled' | 'active' | 'expired' | 'cancelled' | 'suspended';
  isActive: boolean;
  interval: 'monthly' | 'annual';
  currency: string;
  agreedAmountMinor: number;
  startsAt: string;
  endsAt: string;
  timeZone?: string;
  renewedToReference?: string | null;
  cancelledAt: string | null;
  cancellationReason: string;
  suspendedAt: string | null;
  suspensionReason: string;
  plan: { slug: string; version: number; name: string; tier: string };
  scope: ScopeSummary;
  benefits: Benefit[];
};

export type AthletePassRecord = {
  reference: string;
  status: 'active' | 'expired' | 'cancelled' | 'suspended' | 'revoked';
  isValid: boolean;
  token: string;
  tokenPreview: string;
  subscriptionReference: string;
  athlete: { name: string };
  plan: { slug: string; version: number; name: string; tier: string; appearance: string };
  scope: ScopeSummary;
  validFrom: string;
  validUntil: string;
  issuedAt: string;
  verificationCount: number;
  lastVerifiedAt: string | null;
  benefits: Benefit[];
};

export type CurrentPassState = {
  pass: AthletePassRecord | null;
  hasActivePass: boolean;
};

export type PassVerificationResult = {
  valid: boolean;
  reason: string;
  message: string;
  venue: { slug: string; name: string };
  pass?: {
    reference: string;
    status: string;
    tokenPreview: string;
    athleteName: string;
    plan: { slug: string; version: number; name: string; tier: string };
    scope: ScopeSummary;
    validUntil: string;
    verificationCount: number;
    lastVerifiedAt: string | null;
  };
};

export class PassApiError extends PublicRequestError {
  constructor(message: string, readonly code: string) {
    super(message);
  }
}

function isObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function isScope(value: unknown): value is ScopeSummary {
  if (!isObject(value)) return false;
  if (value.type === 'global' && value.venue === null) return true;
  return (
    value.type === 'venue' &&
    isObject(value.venue) &&
    typeof value.venue.slug === 'string' &&
    typeof value.venue.name === 'string'
  );
}

function isBenefits(value: unknown): value is Benefit[] {
  return (
    Array.isArray(value) &&
    value.every(
      (row) =>
        isObject(row) &&
        ['kind', 'status', 'name', 'description'].every((k) => typeof row[k] === 'string') &&
        (row.discountBps === null || typeof row.discountBps === 'number'),
    )
  );
}

function isSubscription(value: unknown): value is SubscriptionRecord {
  return (
    isObject(value) &&
    typeof value.reference === 'string' &&
    ['scheduled', 'active', 'expired', 'cancelled', 'suspended'].includes(String(value.status)) &&
    typeof value.isActive === 'boolean' &&
    ['monthly', 'annual'].includes(String(value.interval)) &&
    typeof value.currency === 'string' &&
    typeof value.agreedAmountMinor === 'number' &&
    typeof value.startsAt === 'string' &&
    typeof value.endsAt === 'string' &&
    (value.timeZone === undefined || typeof value.timeZone === 'string') &&
    (value.renewedToReference == null || typeof value.renewedToReference === 'string') &&
    isObject(value.plan) &&
    typeof value.plan.slug === 'string' &&
    typeof value.plan.version === 'number' &&
    typeof value.plan.name === 'string' &&
    typeof value.plan.tier === 'string' &&
    isScope(value.scope) &&
    isBenefits(value.benefits)
  );
}

function isAthletePass(value: unknown): value is AthletePassRecord {
  return (
    isObject(value) &&
    typeof value.reference === 'string' &&
    typeof value.status === 'string' &&
    typeof value.isValid === 'boolean' &&
    typeof value.token === 'string' &&
    typeof value.tokenPreview === 'string' &&
    typeof value.subscriptionReference === 'string' &&
    isObject(value.athlete) &&
    typeof value.athlete.name === 'string' &&
    isObject(value.plan) &&
    typeof value.plan.slug === 'string' &&
    typeof value.plan.version === 'number' &&
    typeof value.plan.name === 'string' &&
    typeof value.plan.tier === 'string' &&
    typeof value.plan.appearance === 'string' &&
    isScope(value.scope) &&
    typeof value.validFrom === 'string' &&
    typeof value.validUntil === 'string' &&
    typeof value.issuedAt === 'string' &&
    typeof value.verificationCount === 'number' &&
    (value.lastVerifiedAt === null || typeof value.lastVerifiedAt === 'string') &&
    isBenefits(value.benefits)
  );
}

function isVerificationResult(value: unknown): value is PassVerificationResult {
  if (
    !isObject(value) ||
    typeof value.valid !== 'boolean' ||
    typeof value.reason !== 'string' ||
    typeof value.message !== 'string' ||
    !isObject(value.venue) ||
    typeof value.venue.slug === 'string' === false ||
    typeof value.venue.name === 'string' === false
  ) {
    return false;
  }
  if (value.pass === undefined) return true;
  return (
    isObject(value.pass) &&
    typeof value.pass.reference === 'string' &&
    typeof value.pass.status === 'string' &&
    typeof value.pass.tokenPreview === 'string' &&
    typeof value.pass.athleteName === 'string' &&
    isObject(value.pass.plan) &&
    typeof value.pass.plan.name === 'string' &&
    typeof value.pass.plan.tier === 'string' &&
    isScope(value.pass.scope) &&
    typeof value.pass.validUntil === 'string' &&
    typeof value.pass.verificationCount === 'number'
  );
}

async function fetchJson<T>(
  url: string,
  validate: (value: unknown) => value is T,
  options?: { signal?: AbortSignal; csrf?: string; body?: object },
): Promise<T> {
  const isPost = options?.body !== undefined;
  let response: Response;
  try {
    response = await authenticatedFetch(url, {
      credentials: 'same-origin',
      signal: options?.signal ?? (isPost ? AbortSignal.timeout(15_000) : undefined),
      ...(isPost && {
        method: 'POST',
        body: JSON.stringify(options.body),
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': options?.csrf ?? '',
        },
      }),
    });
  } catch {
    throw new PassApiError('Membership services are temporarily unavailable. Try again.', 'unavailable');
  }

  const data: unknown = await response.json().catch(() => undefined);
  if (response.ok && validate(data)) return data;

  if (!response.ok && isObject(data) && typeof data.code === 'string' && typeof data.message === 'string') {
    const retryAfter = Number(response.headers.get('Retry-After'));
    const suffix = retryAfter > 0 ? ` Try again in ${retryAfter} seconds.` : '';
    throw new PassApiError(data.message + suffix, data.code);
  }
  throw new PassApiError('Membership services returned an unexpected response.', 'unavailable');
}

export function getCurrentAthletePass(signal: AbortSignal): Promise<CurrentPassState> {
  return fetchJson(
    '/api/v1/passes/current/',
    (value): value is CurrentPassState =>
      isObject(value) &&
      typeof value.hasActivePass === 'boolean' &&
      (value.pass === null || isAthletePass(value.pass)),
    { signal },
  );
}

export function getSubscriptions(signal: AbortSignal): Promise<{ subscriptions: SubscriptionRecord[]; count: number }> {
  return fetchJson(
    '/api/v1/subscriptions/?limit=20',
    (value): value is { subscriptions: SubscriptionRecord[]; count: number } =>
      isObject(value) &&
      Array.isArray(value.subscriptions) &&
      value.subscriptions.every(isSubscription) &&
      typeof value.count === 'number',
    { signal },
  );
}

export async function rotateAthletePass(reference: string, csrf: string): Promise<AthletePassRecord> {
  const result = await fetchJson(
    `/api/v1/passes/${encodeURIComponent(reference)}/rotate/`,
    (value): value is { pass: AthletePassRecord } => isObject(value) && isAthletePass(value.pass),
    { csrf, body: {} },
  );
  return result.pass;
}

export function verifyAthletePassCode(
  token: string,
  venueSlug: string,
  csrf: string,
): Promise<PassVerificationResult> {
  return fetchJson('/api/v1/passes/verify/', isVerificationResult, {
    csrf,
    body: { token, venueSlug },
  });
}
