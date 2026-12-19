import { PublicRequestError } from '../catalogue/useRequest';

export type BillingInterval = 'monthly' | 'annual';
type Price = { interval: string; currency: string; amountMinor: number };
export type Benefit = { kind: string; status: string; name: string; description: string; discountBps: number | null };
export type MembershipPlan = {
  slug: string; version: number; name: string; tier: string; summary: string; description: string;
  displayOrder: number; appearance: string; isSynthetic: boolean;
  scope: { type: 'global'; venue: null } | { type: 'venue'; venue: { slug: string; name: string } };
  availability: { acceptsNewPurchases: boolean; checkoutEnabled: boolean };
  prices: Price[]; benefits: Benefit[];
};
type MembershipPage = { plans: MembershipPlan[]; count: number; next: string | null; previous: string | null };
const api = '/api/v1/membership-plans/';

function record(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value);
}

function slug(value: unknown): value is string {
  return typeof value === 'string' && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(value);
}

function unsigned(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;
}

function plan(value: unknown): value is MembershipPlan {
  if (!record(value) || !slug(value.slug) || !unsigned(value.version) || value.version === 0 || !unsigned(value.displayOrder)
    || !['name', 'tier', 'summary', 'description', 'appearance'].every((key) => typeof value[key] === 'string')
    || typeof value.isSynthetic !== 'boolean' || !record(value.availability)
    || typeof value.availability.acceptsNewPurchases !== 'boolean' || typeof value.availability.checkoutEnabled !== 'boolean'
    || !record(value.scope) || !Array.isArray(value.prices) || !Array.isArray(value.benefits)) return false;
  const { type, venue } = value.scope;
  if (!(type === 'global' && venue === null) &&
    !(type === 'venue' && record(venue) && slug(venue.slug) && typeof venue.name === 'string')) return false;
  return value.prices.every((row) => record(row) && typeof row.interval === 'string' &&
    typeof row.currency === 'string' && unsigned(row.amountMinor))
    && new Set(value.prices.map((price) => price.interval)).size === value.prices.length
    && value.benefits.every((row) => record(row)
      && ['kind', 'status', 'name', 'description'].every((key) => typeof row[key] === 'string')
      && (row.discountBps === null || unsigned(row.discountBps) && row.discountBps <= 10_000));
}

function invalid(): never {
  throw new PublicRequestError('The membership catalogue sent an unexpected response. Please try again.');
}

async function read(path: string, signal: AbortSignal): Promise<unknown> {
  const response = await fetch(api + path, { signal });
  if (response.status === 404) return null;
  if (!response.ok) throw new PublicRequestError('Membership information is temporarily unavailable. Please try again.');
  return response.json().catch(invalid);
}

async function page(venue: string, signal: AbortSignal, offset = 0, limit = 50): Promise<MembershipPage | null> {
  const params = new URLSearchParams({ limit: String(limit), ...(venue && { venue }), ...(offset && { offset: String(offset) }) });
  const payload = await read('?' + params, signal);
  if (payload === null) return null;
  if (!record(payload) || !Array.isArray(payload.plans) || !payload.plans.every(plan) || !unsigned(payload.count) ||
    ![payload.next, payload.previous].every((link) => link === null || typeof link === 'string')) return invalid();
  return payload as MembershipPage;
}

export async function getMembershipPlans(venue: string, signal: AbortSignal) {
  const first = await page(venue, signal);
  if (first === null) return null;
  const plans = new Map(first.plans.map((item) => [item.slug, item]));
  let next = first.next;
  let offset = first.plans.length;
  // Follow catalogue pagination through this same-origin API, never through a response URL.
  while (next && offset < first.count) {
    const current = await page(venue, signal, offset);
    if (!current?.plans.length) break;
    for (const item of current.plans) plans.set(item.slug, item);
    offset += current.plans.length;
    next = current.next;
  }
  return [...plans.values()];
}

export async function getMembershipPreview(_key: string, signal: AbortSignal) {
  const first = await page('', signal, 0, 3);
  return first?.plans ?? [];
}

export async function getMembershipDetail(key: string, signal: AbortSignal) {
  const [requested, venue] = JSON.parse(key) as [string, string];
  if (!slug(requested)) return null;
  const payload = await read(encodeURIComponent(requested) + '/' + (venue ? '?' + new URLSearchParams({ venue }) : ''), signal);
  return payload === null || plan(payload) && payload.slug === requested ? payload : invalid();
}

export function membershipUrl(slugValue: string | null, interval: BillingInterval = 'monthly', venue = '') {
  const query = new URLSearchParams({ ...(interval === 'annual' && { billing: 'annual' }), ...(venue && { venue }) });
  return '/memberships' + (slugValue ? '/' + encodeURIComponent(slugValue) : '') + (query.size ? '?' + query : '');
}

export function priceFor(plan: MembershipPlan, interval: BillingInterval) {
  return plan.isSynthetic ? plan.prices.find((price) => price.interval === interval && price.currency === 'INR') : undefined;
}

export function venueLabel(plan: MembershipPlan) {
  return plan.scope.type === 'venue' ? plan.scope.venue.name : 'All published venues';
}
