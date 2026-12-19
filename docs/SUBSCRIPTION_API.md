# Subscription architecture and owner API · Phase 3E

Customer subscriptions link an active, email-verified non-privileged customer account to an immutable published `MembershipPlanVersion` and its agreed integer-paise commercial terms (`memberships.0002_subscription`). No public or customer endpoint activates a paid membership directly from plan selection.

## Persistence and lifecycle invariants

| Model | Ownership and integrity |
| --- | --- |
| `Subscription` | Unique 35-character `SUB-` reference, customer foreign key, plan and exact purchased `plan_version`, optional venue scope matching `plan_version.venue`, billing `interval` (`monthly` or `annual`), `currency` (`INR`), integer-paise `agreed_amount_minor`, immutable `terms_snapshot`, UTC validity window `[starts_at, ends_at)`, `status` (`scheduled`, `active`, `expired`, `suspended`, `cancelled`), `provenance` (`verified_order`, `complimentary_grant`, `fixture_seed`), optional `order_reference`, and one-to-one `renewed_from` chain link. |
| `SubscriptionRequest` | Scoped idempotency ledger keyed by `(customer, operation, key_digest)` with SHA-256 payload digest validation for `activate` and `renew` retries. |

## Validity, expiry and renewal rules

- **Anchor time zone:** Uses `venue.time_zone` for venue-scoped plans and `settings.TIME_ZONE` (`Asia/Kolkata`) for global plans, persisted in UTC as `[starts_at, ends_at)`.
- **Calendar intervals:** Monthly subscriptions advance by 1 calendar month in the anchor time zone (clamping month-end dates such as Jan 31 to Feb 28/29); annual subscriptions advance by 1 calendar year (clamping Feb 29 to Feb 28 on non-leap years).
- **Scheduler-independent expiry:** Any `active` or `scheduled` subscription whose `ends_at <= now` resolves immediately as `expired` (`isActive: false`) without waiting for a background job. Zero grace period applies.
- **Scope exclusivity:** At most one active or scheduled subscription may exist per scope (global or specific venue).
- **Renewal boundaries:** Early renewals (`now < prior.ends_at`) start seamlessly at `prior.ends_at` with `status: "scheduled"`; post-expiry renewals start immediately at `now` with `status: "active"`. Renewals always bind to the currently published version of the plan at renewal time while leaving historical records untouched.
- **Internal activation boundary:** `activate_subscription` and `renew_subscription` support `complimentary_grant` with active verified platform superadmin authority and audit, or `fixture_seed` for isolated local synthetic testing. Only the atomic payment workflow can create `verified_order` subscriptions. It uses the paid order’s exact frozen terms. The database permits only one commercial subscription per order. Paid renewal remains a future workflow. [Commerce API](COMMERCE_API.md)

## Owner-scoped REST routes

All routes sit under `PRIVATE_API_PREFIXES`, require an active, email-verified non-privileged customer session, and return `Cache-Control: no-store`. Cross-account or malformed references return HTTP 404 (`subscription_not_found`).

| Method and path | Contract |
| --- | --- |
| `GET /api/v1/subscriptions/` | Paginated owner subscription history (`{ subscriptions, count, nextOffset, previousOffset }`) ordered by `-starts_at, -id`. Supports optional `status` (`scheduled`, `active`, `expired`, `suspended`, `cancelled`), `limit` (1–50, default 24), and `offset`. |
| `GET /api/v1/subscriptions/current/` | Returns `{ subscription, scheduledRenewal, hasActiveMembership }` resolved against current UTC time. Supports optional `venue` slug filter. |
| `GET /api/v1/subscriptions/{reference}/` | Returns the owner's single subscription object for `SUB-[0-9A-F]{31}`. |

| Subscription fields | Meaning |
| --- | --- |
| `reference`, `status`, `isActive` | Server-generated `SUB-` identifier, effective lifecycle status at response time, and boolean active check (`starts_at <= now < ends_at` and `status == "active"`). |
| `plan` | `{ slug, version, name, tier, appearance }` captured from the purchased version snapshot. |
| `scope` | `{ type: "global", venue: null }` or `{ type: "venue", venue: { slug, name } }`. |
| `interval`, `currency`, `agreedAmountMinor` | Purchased billing interval, `INR` currency code, and historical integer-paise total (`0` for audited complimentary grants). |
| `startsAt`, `endsAt`, `timeZone` | Canonical UTC ISO-8601 validity boundaries and anchor IANA time zone. |
| `provenance`, `orderReference` | Activation provenance and linked order reference (`null` when absent). |
| `renewedFromReference`, `renewedToReference` | Explicit renewal chain references (`null` when unlinked). |
| `benefits`, `createdAt` | Immutable benefit snapshot from the purchased version and UTC creation timestamp. |
