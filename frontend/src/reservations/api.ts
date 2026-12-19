import { authenticatedFetch } from '../identity/authenticatedFetch';
import { PublicRequestError } from '../catalogue/useRequest';
import type { Slot } from '../facilities/data';
import type { User } from '../identity/api';

export type Reservation = Slot & {
  reference: string; status: 'confirmed' | 'cancelled'; date: string; timeZone: string;
  venue: { slug: string; name: string }; facility: { slug: string; name: string };
  createdAt: string; cancelUntil: string; cancelledAt: string | null; cancellationReason: string;
};
type History = { reservations: Reservation[]; count: number; nextOffset: number | null; previousOffset: number | null };
export type BookingInput = { venueSlug: string; facilitySlug: string; startsAt: string };
const root = '/api/v1/reservations/';
export const historyPath = '/account?section=reservations';
export const detailPath = (reference: string) => '/account/reservations/' + encodeURIComponent(reference);
export const authPath = (screen: 'login' | 'verify-email', next: string) => '/' + screen + '?next=' + encodeURIComponent(next);
export const isCustomer = (user: User | null | undefined) => Boolean(
  user?.emailVerified && user.status === 'active' && !user.isPlatformSuperadmin && (user.canActAsAthlete ?? !user.venueRoles.length),
);

export class ReservationError extends PublicRequestError {
  constructor(message: string, readonly code: string, readonly uncertain = false) { super(message); }
}
export const sessionIssues = ['csrf_failed', 'authentication_required', 'verification_required', 'customer_required'];

function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}
function named(value: unknown) {
  return object(value) && typeof value.slug === 'string' && typeof value.name === 'string';
}
const stamp = (value: unknown) => typeof value === 'string'
  && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value) && Number.isFinite(Date.parse(value));
function reservation(value: unknown): value is Reservation {
  return object(value) && /^SS-[0-9A-F]{32}$/.test(String(value.reference))
    && ['confirmed', 'cancelled'].includes(String(value.status))
    && typeof value.date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value.date)
    && Number.isFinite(Date.parse(value.date)) && typeof value.timeZone === 'string'
    && named(value.venue) && named(value.facility)
    && ['startsAt', 'endsAt', 'localStartsAt', 'localEndsAt', 'createdAt', 'cancelUntil'].every((key) => stamp(value[key]))
    && (value.status === 'confirmed' ? value.cancelledAt === null : stamp(value.cancelledAt))
    && typeof value.cancellationReason === 'string';
}
function history(value: unknown): value is History {
  return object(value) && Array.isArray(value.reservations) && value.reservations.every(reservation)
    && Number.isSafeInteger(value.count) && [value.previousOffset, value.nextOffset].every(
      (offset) => offset === null || Number.isSafeInteger(offset) && Number(offset) >= 0 && Number(offset) <= 100000,
    );
}

async function request<T>(path: string, validate: (value: unknown) => value is T, options?: {
  signal?: AbortSignal; csrf?: string; key?: string; body?: object;
}): Promise<{ value: T; replay: boolean }> {
  const mutation = options?.body !== undefined;
  const unavailable = () => new ReservationError('Reservation services are temporarily unavailable. Try again.', 'unavailable', mutation);
  let response: Response;
  try {
    response = await authenticatedFetch(root + path, {
      credentials: 'same-origin', signal: options?.signal ?? (mutation ? AbortSignal.timeout(15_000) : undefined),
      ...(mutation && {
        method: 'POST', body: JSON.stringify(options.body),
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': options?.csrf ?? '', 'Idempotency-Key': options?.key ?? '' },
      }),
    });
  } catch {
    throw unavailable();
  }
  const data: unknown = await response.json().catch(() => undefined);
  if (response.ok && validate(data)) return { value: data, replay: response.headers.get('Idempotent-Replay') === 'true' };
  if (!response.ok && object(data) && typeof data.code === 'string' && typeof data.message === 'string') {
    const retryAfter = Number(response.headers.get('Retry-After'));
    const messages = object(data.fields) ? Object.values(data.fields).flat().filter((value) => typeof value === 'string') : [];
    const message = [data.message, ...messages, retryAfter > 0 ? `Try again in ${retryAfter} seconds.` : ''].filter(Boolean).join(' ');
    throw new ReservationError(message, data.code, mutation && response.status >= 500);
  }
  throw unavailable();
}

export async function getHistory(query: string, signal: AbortSignal) {
  return (await request('?' + query, history, { signal })).value;
}

export async function getReservation(reference: string, signal: AbortSignal) {
  return (await request(encodeURIComponent(reference) + '/', (value): value is Reservation =>
    reservation(value) && value.reference === reference, { signal })).value;
}

export function createReservation(body: BookingInput, key: string, csrf: string) {
  return request('', (value): value is Reservation => reservation(value) && value.status === 'confirmed'
    && Date.parse(value.startsAt) === Date.parse(body.startsAt)
    && value.venue.slug.toLowerCase() === body.venueSlug.toLowerCase()
    && value.facility.slug.toLowerCase() === body.facilitySlug.toLowerCase(), { body, key, csrf });
}

export async function cancelReservation(reference: string, reason: string, key: string, csrf: string) {
  return (await request(encodeURIComponent(reference) + '/cancel/', (value): value is Reservation =>
    reservation(value) && value.reference === reference && value.status === 'cancelled', { body: { reason }, key, csrf })).value;
}
