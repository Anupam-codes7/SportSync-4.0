# Reservation API · Phase 2.3A–B

Use same-origin requests with trailing slashes. Reservation history and writes require an active, verified customer session. Platform and venue staff accounts are ineligible. Send JSON and the latest `X-CSRFToken` on both POST routes. See the [identity contract](IDENTITY_API.md) for session and CSRF handling.

| Method and path | Request and response |
| --- | --- |
| POST `/api/v1/reservations/` | Send `{ venueSlug, facilitySlug, startsAt }` and `Idempotency-Key`. Returns 201 with the committed confirmation, or 200 on successful replay. Use the slot's UTC start with seconds, hours 00–23, and `Z` or `+00:00`. |
| GET `/api/v1/reservations/` | Owner history sorted by start descending. Optionally send `status=confirmed` or `cancelled`, `period=upcoming` or `past`, `limit` (default 24, maximum 50), and `offset` (0–100000). Period filters apply to confirmed records before pagination. Upcoming includes in-progress bookings and sorts earliest first. Returns `{ reservations, count, nextOffset, previousOffset }`. |
| GET `/api/v1/reservations/{reference}/` | Owner-only detail with current state. |
| POST `/api/v1/reservations/{reference}/cancel/` | Send `{}` or `{ reason }` (up to 200 characters), with optional `Idempotency-Key`. Returns 200 with the cancelled record. Repeated unkeyed calls preserve the first cancellation time and reason. |
| GET `/api/v1/venues/{venue}/facilities/{facility}/booking-availability/?date=YYYY-MM-DD` | Public, venue-local date from today through 90 days ahead. Extends the [facility schedule payload](FACILITY_API.md) with `mode: "reservation_aware"`, `bookableCount`, and the per-slot flags below. |

The confirmation includes the server-generated `reference`, `status`, historical venue and facility names and slugs, `date`, `timeZone`, `localStartsAt` and `localEndsAt` with offsets, UTC `startsAt`, `endsAt`, `createdAt`, `cancelUntil`, and the nullable `cancelledAt` and optional text `cancellationReason` (empty string when absent). The frontend uses this payload for its printable confirmation and reduced-motion presentation. Financial receipts come in Phase 3. [Synthetic requests and responses](fixtures/reservation-api.json)

`scheduleEligible` is true on the slots returned. Schedule exclusions are omitted. `occupied` reflects a committed confirmed overlap. `policyEligible` applies the date window and minimum notice. `bookable` requires schedule and policy eligibility with no committed overlap. The top-level `status` describes the schedule, so use `bookableCount` to discover whether any slots currently accept bookings. The feed is advisory, carries no reservation identities or private data, and the write revalidates everything under lock.

The booking write checks the customer's confirmed reservations, training sessions and event commitments under the account lock. Overlap returns HTTP 409 with `reservation_conflict`, `training_conflict` or `event_conflict`. Adjacent slots are allowed. Training and event admission and promotion check bookings using the same account row. Public facility availability includes scheduled training and event occupancy and exposes no customer commitments. [Training enrolment API](COACHING_API.md#session-enrolment-and-waitlists) · [Events API](EVENTS_API.md)

## Policies and retries

- Book one configured slot on one facility. Participant capacity is independent of occupancy. UTC intervals are half-open `[start, end)`, allowing adjacent bookings. Venue-local today through today plus 30 days is inclusive. The start may equal now plus 30 minutes.
- The owner can cancel up to and including two hours before start. A booking made within that two-hour interval is immediately outside the cancellation window. A successful cancellation releases occupancy at commit and preserves history.
- Generate an opaque random key for each intended creation, such as `crypto.randomUUID()`. The key accepts 8–128 characters from `A–Z a–z 0–9 . _ ~ -`. It is scoped to the authenticated account and operation, and is bound to canonical input. An identical successful replay returns the original outcome with `Idempotent-Replay: true`. A create replay returns the original confirmation even after cancellation. Use detail for current state. Reuse with different input returns 409 while the record is retained.
- Retain the same key and payload when the user explicitly retries an uncertain outcome. Refresh availability after an occupancy conflict. Use a new key for changed booking intent, and avoid automatic mutation retries. Failed mutations do not consume a key. Successful key records stay for at least seven days, after which replay is no longer guaranteed.

| HTTP | Reservation error codes and handling |
| --- | --- |
| 400 | `booking_window`, `validation_error` with field arrays, or `invalid_request`. |
| 401 / 403 | `authentication_required`, `verification_required`, `customer_required`, `csrf_failed`. Refresh session state after an authentication or CSRF error. |
| 404 | `facility_not_found` or `reservation_not_found`. A foreign reservation looks the same as a missing reservation. |
| 405 / 413 / 415 | Method, body size or content type rejected by the shared identity endpoint. |
| 409 | `slot_occupied`, `slot_ineligible`, `cancellation_cutoff`, `idempotency_conflict`. |
| 429 | `rate_limited` with `Retry-After`. Each mutation has an account and IP limit per 15-minute window (24 per account and 60 per IP). |
| 503 | `reservation_busy` with `Retry-After`, `schedule_unavailable` or `identity_unavailable`. |

Private errors use `{ code, message, fields? }`. Public availability uses the existing facility DRF errors, including 400 for malformed or out-of-range dates, 404 for nonpublic inventory and 503 for an unavailable time zone. Availability and private reservation responses use `Cache-Control: no-store` on success.

## Frontend routes

- `/venues/:venueSlug/facilities/:facilitySlug/book?date=YYYY-MM-DD` preserves the venue and date across sign-in. The user selects and reviews a slot before explicit submission. An uncertain create keeps the account-scoped intent and idempotency key in tab storage for explicit retry or consultation of owner history.
- `/account?section=reservations` groups each history page into upcoming, past and cancelled reservations with server-side status filtering. `/account/reservations/:reference` serves current owner detail, cancellation and static printing. Fresh creates animate the immediate confirmation. Reloading it opens current owner detail without repeating the animation. Successful replays fetch current detail before rendering.

## Persistence and operational coordination

`reservations.0001_initial` adds two InnoDB tables. The reservation protects its existing account and facility foreign keys, uses a unique reference and checks interval and state consistency. Its JSON snapshot preserves historical venue and facility display data and local time offsets. The occupancy index begins with facility and status, and the history index begins with customer and descending start. The request table protects the booking relation, uniquely indexes customer, operation and key digest, and indexes creation time for cleanup. Reservation status and optional cancellation details provide the customer audit trail.

Create and cancel lock the customer row first, then the facility, and commit state and request record together. InnoDB allows up to one second per row-lock wait for these operations, with three transaction attempts for deadlocks or lock timeouts. The facility lock serializes overlap checks and writes, including when the occupancy query is empty. Platform-superuser inventory edits lock the venue then its affected facilities in primary-key order. An edit that would invalidate an outstanding confirmation rolls back. Sustained admin contention prompts the operator to review and retry. Facility-to-venue assignment is immutable in admin after creation. Operational writers must use this coordination boundary. Future disruption handling needs its own authorized workflow. [MySQL locking reads](https://dev.mysql.com/doc/refman/8.4/en/innodb-locking-reads.html)

Run `& ./.venv/Scripts/python.exe tools/local_mysql.py manage runtime prune_reservation_requests` to remove request records strictly older than the retention period. The command leaves reservation history intact. The reservation mutation and history endpoints inherit the local identity gate. Live Google Security checks and production identity safeguards remain open. [Phase 2.4 verification](../PRODUCTION_AUDIT.md#phase-24-reservation-concurrency-and-integrity--12-december-2026)
