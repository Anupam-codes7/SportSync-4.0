# Commerce API · Phases 3H–L

Phase 3H established tax profiles, leads and pending orders. Phase 3I adds local synthetic offline payment reconciliation, subscription and athlete pass activation, and read-only financial documents. [Financial architecture](COMMERCE_ARCHITECTURE.md)

## Tax-inclusive integer-paise pricing & `TaxProfile`

- Published `MembershipPrice.amount_minor` values represent the final customer payable gross total (**Inclusive of all applicable taxes (including GST)**): Silver ₹999/mo or ₹9,999/yr; Gold ₹1,999/mo or ₹19,999/yr; Platinum ₹3,499/mo or ₹34,999/yr.
- `calculate_inclusive_tax` uses pure integer paise arithmetic with deterministic half-up rounding (`base_amount_minor + tax_amount_minor == total_amount_minor`), reconciling individual tax components strictly to `tax_amount_minor` with zero floating-point math and zero division-by-zero risk.
- `TaxProfile` distinguishes `taxable`, `exempt`, `zero_rated`, `unregistered`, and `unknown` treatments. `unknown` profiles cannot be published or used for orders (`409 tax_treatment_unverified`).
- Venue-specific published `TaxProfile` rows take precedence over the global published `TaxProfile`. At most one published `TaxProfile` may exist per venue or global scope (`published_scope_key` generated column + unique constraint). *Limitation:* A single active profile per venue suits initial membership offers; multi-product or inter-state place-of-supply rules require future product-tax classification approval.
- Live operational orders require `is_synthetic=False`, `is_verified_for_production=True`, and `COMMERCE_LIVE_TAX_ENABLED=True` (legal GST rates, SAC codes, and GSTIN registration remain a production release gate).

## Private API endpoints (`Cache-Control: no-store`)

| Method and path | Role & contract |
| --- | --- |
| `GET /api/v1/orders/` | Verified customer: lists own `MembershipOrder` snapshots (`{ orders, count }`) with real-time half-open `effective_status()`. |
| `POST /api/v1/orders/` | Verified customer: creates a `pending_payment` order (`provenance: customer_checkout`) with `Idempotency-Key` support (`201` created, `200` + `Idempotent-Replay: true` on matching retry, `409 idempotency_conflict` on payload mismatch). |
| `GET /api/v1/orders/{reference}/` | Verified customer: retrieves own order snapshot (`404` for other users). |
| `POST /api/v1/orders/{reference}/cancel/` | Verified customer: idempotently cancels own unexpired `pending_payment` order (`now < expires_at`). |
| `GET /api/v1/sales/leads/` | Venue staff (`receptionist`, `sales_executive`, `admin`) or platform superadmin: lists leads scoped to authorized venues. |
| `POST /api/v1/sales/leads/` | Venue staff: creates a venue-scoped prospect or customer lead (`new`). Never auto-creates user accounts or activates subscriptions. |
| `PATCH /api/v1/sales/leads/{reference}/` | Venue staff update an open lead’s status, follow-up, notes or assignee. Assignment to another staff member requires a venue administrator or platform superadmin. Only successful reconciliation can mark a lead `converted`. |
| `GET /api/v1/sales/orders/` | Venue staff: lists orders originating at authorized venues. |
| `POST /api/v1/sales/orders/` | `sales_executive`, venue `admin`, or superadmin (`receptionist` returns `403 staff_order_forbidden`): creates a `staff_assisted` `pending_payment` order preserving `customer`, `created_by`, and `originating_venue` even on global plans. |
| `POST /api/v1/sales/orders/{reference}/cancel/` | `sales_executive`, venue `admin`, or superadmin: cancels an unexpired `pending_payment` order at an authorized venue with mandatory `reason` and `LogEntry` audit. |

## Order lifecycle

- Orders expire 24 hours after creation (`now >= expires_at`). Expired and cancelled orders are terminal. Expiry can return a linked `order_initiated` lead to `qualified` when no other unexpired pending order exists.
- Operational sweep command: `python tools/local_mysql.py manage runtime expire_pending_orders`.
- Order payloads include nullable `paidAt`. Only successful reconciliation sets status `paid`. Cancellation of paid orders returns `409 order_not_pending`.

## Payment and document routes

| Method and path | Contract |
| --- | --- |
| `GET /api/v1/orders/{reference}/payments/` | Owner payment history. Accepts `limit` (1–50, default 25) and `offset`. Returns `{ payments, nextOffset }`. |
| `POST /api/v1/orders/{reference}/payments/` | The verified owner of a pending order submits an Offline UPI or bank transfer claim. |
| `GET /api/v1/orders/{reference}/receipt/` | The verified owner can read the issued invoice and receipt. |
| `GET /api/v1/sales/payments/` | Reception, sales, venue administrators and platform superadmins list scoped payments. Same pagination with optional `status`. |
| `POST /api/v1/sales/orders/{reference}/payments/` | Reception, sales, venue administrators or platform superadmins record a scoped claim. Staff can record potential received funds for terminal orders for independent review. |
| `POST /api/v1/sales/payments/{paymentReference}/verify/` | Independent venue administrator or platform superadmin confirms received funds from reconciliation evidence. Returns `verified` or `unreconciled` with a reason. |
| `POST /api/v1/sales/payments/{paymentReference}/reject/` | Independent venue administrator or platform superadmin confirms an invalid claim with no received funds. |
| `GET /api/v1/sales/orders/{reference}/receipt/` | Authorized scoped staff can read both issued documents. |

Staff scope uses the originating venue when present, otherwise the plan venue. Global orders without a venue require a platform superadmin. Coaches have no payment or financial document access. Each mutation requires a current verified session, a fresh password proof from `/api/v1/auth/reauthenticate/`, Django CSRF/origin checks, and `Idempotency-Key` (8–128 URL-safe characters). Rate limits apply by account and IP. A matching replay returns `200` and `Idempotent-Replay: true`. A changed payload returns `409 idempotency_conflict`.

- **Record** accepts `{ method, amountMinor, externalReference?, claimedPaidAt? }`, where the allowed method is `cash`, `offline_upi`, `bank_transfer` or `external_card_terminal` within the actor’s permission. A non-cash transaction reference is required. Cash omits it. An optional claimed timestamp must carry an offset and remains an unverified claim. Success returns `201 { payment }` with `status: submitted`.
- **Verify** accepts `{ receivedAmountMinor, receivedAt, evidenceReference }`. The reviewer supplies a timestamp with an offset and a reference to an independent reconciliation record. The received amount must equal the order total for activation. A terminal order, mismatched amount or failed dependent operation yields `200 { payment }` with `status: unreconciled`, the confirmed received amount and reason. Funds remain pending manual reconciliation. A reference already reserved elsewhere returns `409 transaction_reference_reserved` or `409 evidence_reference_reserved`.
- **Reject** accepts `{ reason, confirmedInvalid: true }`. Reason values are `no_funds_received`, `incorrect_reference`, `duplicate_claim` and `incorrect_claim`. Only a submitted claim can be rejected. The confirmation releases its external reference and retains the claim, decision and audit trail.
- **Read** responses contain masked references. The payment object distinguishes `amountMinor` and `claimedPaidAt` from `receivedAmountMinor` and `receivedAt`. Only scoped staff see `maskedEvidenceReference`. The document response is `{ invoice: { reference, issuedAt }, receipt: { reference, issuedAt }, snapshot }`. The shared immutable snapshot contains customer, venue, issuer, plan version, billing interval, subscription, gross/base/tax/paid amounts, tax components, method and timestamps. Documents are available after successful activation and prominently carry **DEMONSTRATION DOCUMENT — NOT A STATUTORY TAX INVOICE**.

Out-of-scope records and documents return `404`. Missing fresh proof returns `403 fresh_authentication_required`. An already-reviewed payment returns `409 payment_already_reviewed` for a new key. An unavailable lock can return `503 commerce_busy`. To retry an uncertain write, keep the same idempotency key and payload. Payment references accept provider transaction IDs and reconciliation IDs only. Keep card numbers, CVV, PIN, OTP, UPI credentials, bank credentials and statements out of all requests.

## Workspace reads and local checkout

`GET /api/v1/sales/leads/{reference}/` returns a venue-scoped lead. `GET /api/v1/sales/orders/{reference}/` returns an order in the same scope as its payment records. `GET /api/v1/sales/orders/{reference}/payments/` uses the payment history format. Staff payment responses include `recordedBy: { id, name }` and `venueSlug`. `GET /api/v1/sales/payments/?reference=` matches an exact payment or order reference. Customer responses omit maker identity.

`POST /api/v1/sales/customers/lookup/` accepts `{ email, venueSlug }` and returns `{ customer: { id, email, name } }`. It is rate-limited and protected by the existing same-origin session and CSRF checks. Venue staff must have a current role at that venue, and the eligible customer must have an existing lead, order or reservation association at that venue. A platform superadmin can look up an eligible customer by exact email without that association. Reception can record claims but only sales executives and administrators can create assisted orders. [Django CSRF guidance](https://docs.djangoproject.com/en/6.0/howto/csrf/)

Local users review offers at `/memberships/:slug/checkout`, track orders at `/account/orders`, and open financial documents from paid order details. `/commerce` serves the staff workspace. It uses fresh password proof for payment writes. Payment form data stays in the current page. Only the customer checkout idempotency key and its public plan selection are kept in session storage for uncertain retries. `tools/local_mysql.py manage runtime seed_demo_checkout` enables demo checkout with a synthetic profile and preserves existing tax profiles. The fixture allocates no tax and represents no operational tax treatment.

`/account/orders/{reference}/documents` and `/commerce/orders/{reference}/documents` use the existing authorized receipt GET. `?view=invoice` selects the invoice. The default view is the receipt. A paid customer order can show the printer only after a valid issued document response. Replay does not call the API. Refresh and direct navigation only read existing records. The Print control prints the selected A4 document through the browser. Choose **Save as PDF** in that dialog to save a copy. [Browser print](https://developer.mozilla.org/en-US/docs/Web/API/Window/print) · [Paged layout](https://developer.mozilla.org/en-US/docs/Web/CSS/@page)

## Refund and reconciliation routes

All routes are under `/api/v1/`, return private data without caching, and enforce owner or venue scope. Mutations require CSRF and an `Idempotency-Key`. Staff financial writes and audit reads also require fresh password proof. Synthetic local mode is required for settlement mutations.

| Route | Behavior |
| --- | --- |
| `GET/POST orders/{order}/refunds/` and `sales/orders/{order}/refunds/` | List cases and eligible payment/reason pairs. Open a case with `paymentReference`, `reason`, `supportReference`. |
| `POST orders/refunds/{refund}/withdraw/` | Owner withdrawal before payout work begins. |
| `GET sales/refunds/` and `sales/refunds/{refund}/` | Scoped queue with status, exact reference and offset filters, and detailed evidence with masked references. |
| `POST sales/refunds/{refund}/{action}/` | Approve, reject, start payout work, record, verify, invalidate, resolve disputed evidence, withdraw or finalize. Each action has a strict field allowlist. Verification can leave `resolutionPending` for an idempotent retry with `finalize`. |
| `GET/POST sales/reconciliations/` and `sales/reconciliations/{case}/` | Review the queue and register legacy unallocated payments. Start, escalate, or confirm a duplicate from independently reviewed evidence. A verified return resolves its linked unallocated case. |
| `GET sales/orders/{order}/audit/` | Combined scoped payment and case events, with sensitive digests omitted. |
| `GET orders/adjustments/{document}/` and `sales/adjustments/{document}/` | Authorized immutable adjustment or return acknowledgment. Browser printing uses the existing financial A4 layout. |

An approval returns `approvedAmountMinor`. `returnedAmountMinor` counts independently verified money only. Disputed or excess evidence remains tracked separately, and unresolved conflicts block new payout work. An invalid return or duplicate review does not alter the original payment, invoice, receipt or order. [Financial policy and locks](COMMERCE_ARCHITECTURE.md#phase-3l-refunds-and-reconciliation)
