import { authenticatedFetch } from '../identity/authenticatedFetch';
import { PublicRequestError } from '../catalogue/useRequest';
import type { User } from '../identity/api';
import type { Benefit, BillingInterval } from '../memberships/data';

type Named = { slug: string; name: string };
export type Contact = { id: number; email: string; name?: string };
export type Order = {
  reference: string; status: 'pending_payment' | 'paid' | 'expired' | 'cancelled'; customer: Contact;
  plan: Named & { version: number }; planScope: { type: string; venue: Named | null }; originatingVenue: Named | null;
  interval: BillingInterval; totalAmountMinor: number; baseAmountMinor: number; taxAmountMinor: number;
  createdAt: string; expiresAt: string; paidAt: string | null; cancelledAt: string | null; cancellationReason: string;
  termsSnapshot: { isSynthetic: boolean; benefits: Benefit[] };
};
export const methods = { cash: 'Cash', offline_upi: 'Offline UPI', bank_transfer: 'Bank transfer', external_card_terminal: 'External card terminal' };
export type Payment = {
  reference: string; orderReference: string; method: keyof typeof methods;
  status: 'submitted' | 'verified' | 'unreconciled' | 'rejected'; amountMinor: number;
  createdAt: string; reviewedAt: string | null; claimedPaidAt: string | null; receivedAt: string | null;
  receivedAmountMinor: number | null; maskedExternalReference: string | null; maskedEvidenceReference?: string | null;
  outcomeReason: string | null; recordedBy?: { id: number; name: string }; venueSlug?: string | null;
};
export type Lead = {
  reference: string; venue: Named; status: string; customer: Contact | null;
  prospect: { name: string; email: string; phone: string }; notes: string;
  preferredInterval: BillingInterval | null; interestedPlanSlug: string | null; followUpAt: string | null;
};
export type Documents = {
  invoice: { reference: string; issuedAt: string }; receipt: { reference: string; issuedAt: string };
  snapshot: { synthetic: true; notice: string; taxDisclosure: string; orderReference: string; paymentReference: string; subscriptionReference: string;
    customer: { name: string; email: string }; issuer: { name: string }; venue: Named | null;
    plan: Named & { version: number }; interval: BillingInterval; currency: 'INR'; taxTreatment: string;
    grossAmountMinor: number; totalPaidMinor: number;
    baseAmountMinor: number; taxAmountMinor: number; taxComponents: { code: string; label: string; amountMinor: number }[];
    method: keyof typeof methods; maskedExternalReference: string | null; verifiedAt: string; receivedAt: string };
};

export const orderRef = /^ORD-[0-9A-F]{30}$/;
export const leadRef = /^LEAD-[0-9A-F]{30}$/;
export const paymentRef = /^PAY-[0-9A-F]{30}$/;
export const orderPath = (reference: string, staff = false) => `${staff ? '/commerce' : '/account'}/orders/${encodeURIComponent(reference)}`;
export const checkoutPath = (slug: string, interval: BillingInterval, venue = '') =>
  `/memberships/${encodeURIComponent(slug)}/checkout?` + new URLSearchParams({ billing: interval, ...(venue && { venue }) });
export const orderApi = (reference: string, staff = false) => `${staff ? 'sales/' : ''}orders/${encodeURIComponent(reference)}/`;
const financeRoles = ['admin', 'sales_executive', 'receptionist'];

export function hasCommerceRole(user: User, roles = financeRoles, venue?: string | null) {
  return user.isPlatformSuperadmin || (venue !== null && user.venueRoles.some((grant) =>
    roles.includes(grant.role) && (venue === undefined || venue === grant.venueSlug)));
}

export class CommerceError extends PublicRequestError {
  constructor(message: string, readonly code: string, readonly uncertain = false) { super(message); }
}

export const sessionErrors = ['authentication_required', 'verification_required', 'csrf_failed', 'staff_required', 'financial_role_required'];
export const commerceSession = new EventTarget();
type Read = { signal?: AbortSignal };
type Write = { csrf: string; body: object; key?: string; method?: 'PATCH' };

export async function commerce<T>(path: string, options: Read | Write = {}): Promise<T> {
  const write = 'body' in options ? options : undefined;
  const failure = new CommerceError(write ? 'The request outcome is unknown. Retry the same details or check the latest status.'
    : 'Commerce is temporarily unavailable. Try refreshing.', 'unavailable', !!write);
  let response: Response;
  try {
    response = await authenticatedFetch('/api/v1/' + path, {
      credentials: 'same-origin', cache: 'no-store', signal: 'signal' in options ? options.signal : (write && AbortSignal.timeout(15_000)),
      ...(write && { method: write.method ?? 'POST', body: JSON.stringify(write.body), headers: {
        'Content-Type': 'application/json', 'X-CSRFToken': write.csrf, ...(write.key && { 'Idempotency-Key': write.key }),
      } }),
    });
  } catch { throw failure; }
  const data = await response.json().catch(() => null);
  if (response.ok && data && typeof data === 'object' && !Array.isArray(data)) return data as T;
  if (!response.ok && data && typeof data.code === 'string' && typeof data.message === 'string') {
    if (!write && sessionErrors.includes(data.code)) commerceSession.dispatchEvent(new Event('refresh'));
    const fields = data.fields ? Object.values(data.fields).flat().filter((entry) => typeof entry === 'string') : [];
    const delay = Number(response.headers.get('Retry-After'));
    throw new CommerceError([data.message, ...fields, delay > 0 ? `Try again in ${delay} seconds.` : ''].filter(Boolean).join(' '),
      data.code, !!write && response.status >= 500);
  }
  throw failure;
}

export const getOrder = (reference: string, staff: boolean, signal: AbortSignal) => commerce<{ order: Order }>(orderApi(reference, staff), { signal });
export const getPayments = (path: string, signal: AbortSignal) => commerce<{ payments: Payment[]; nextOffset: number | null }>(path, { signal });
export const getOrders = (path: string, signal: AbortSignal) => commerce<{ orders: Order[]; count: number }>(path, { signal });
export const getLeads = (path: string, signal: AbortSignal) => commerce<{ leads: Lead[]; count: number }>(path, { signal });
