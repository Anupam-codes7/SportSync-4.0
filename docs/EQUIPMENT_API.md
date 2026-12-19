# Equipment

Equipment is a free demonstration loan. A published item can appear at several venues with independent inventory. An individual item uses coded assets and per-asset issue, condition and return records. A bulk item uses counts for on-hand, issued, damaged and maintenance units.

## API

Paths below are relative to `/api/v1/equipment/`. The SPA exposes `/equipment`, `/equipment/:reference`, `/account/equipment` and `/staff/equipment`.

| Method and path | Use |
| --- | --- |
| GET `/` | Published catalogue with `q`, `sport`, `category` and `venue` filters and filter options. |
| GET `/{item}/` | Item specifications and venue availability. Pass `venue`, `startsAt` and `dueAt` for a specific window. |
| GET and POST `/me/rentals/` | Own history and reservation creation. Create with `stock`, `quantity`, `startsAt`, `dueAt` and optionally `reservation` or `enrolment`. |
| GET `/me/commitments/?venue={slug}` | Own eligible confirmed bookings and scheduled enrolments. |
| PATCH `/me/rentals/{rental}/cancel/` | Cancel an eligible owned reservation, with an optional reason. |
| GET `/staff/` | Scoped inventory and rental queue. Supports `venue`, `q` and `status`. Coaches receive relevant equipment from assigned upcoming sessions. |
| POST `/staff/items/`, PATCH `/staff/items/{item}/` | Create, edit, publish or archive an item. Tracking mode and slug are fixed on creation. Updating a shared catalogue item requires administrative scope in every attached venue. |
| POST `/staff/items/{item}/stocks/` | Attach stock to an authorized venue. |
| GET `/staff/stocks/{stock}/` | Asset, condition and maintenance detail, with administrative audit history. |
| POST `/staff/stocks/{stock}/{adjust,register,retire,maintenance}/` | Recount bulk stock, register or retire coded assets, or open a maintenance hold. |
| POST `/staff/stocks/{stock}/maintenance/{case}/clear/` | Clear a hold after a recorded inspection. |
| POST `/staff/rentals/{rental}/{issue,return,cancel}/` | Record physical issue or physical return, or cancel an unissued loan. |

Use the existing verified session and CSRF token on private writes. Reservation, issue and return accept a required `Idempotency-Key`. Reusing the key with a different request returns a conflict. Returns also require the last observed `expectedReturned`, so concurrent submissions using different keys cannot both release the same units. Public responses omit asset codes, customers and staff audit records. The staff queue returns up to 100 loans per filter, and stock detail returns up to 60 maintenance cases and 80 audit events.

## Allocation and lifecycle

- Borrow between one and 25 units. A rental window is half-open and can last at most 14 × 24 hours. Timestamps accept ISO 8601 offsets or wall times in the selected venue's timezone. Creation tolerates a start up to five minutes in the past. A future start has no separate horizon.
- A quote subtracts physically issued stock still on loan, damaged and held stock, and the peak demand of overlapping unissued reservations. The write recalculates under the venue stock lock. An overdue item occupies stock until its physical return. Returned units release only their own allocation. Retired assets stay in history and are unavailable.
- Collection opens at the start and closes at the due time. Customers can cancel before physical issue while the reservation is still eligible, including after the start. Uncollected reservations cease holding stock at the due time and appear expired. Issued loans remain open through overdue and partial return until all issued units are accounted for.
- An optional facility reservation or confirmed training enrolment must belong to the borrower, share the venue and overlap the loan window. Losing that commitment to cancellation automatically cancels an unissued linked loan in the same transaction. Issued loans remain returnable.
- Planned maintenance and inventory reductions preserve reserved capacity. Physical damage is quarantined immediately, which can leave a scheduled reservation short. Bulk damaged units move into maintenance with the explicit `fromDamaged` flag. Clearance releases only units held by that case. Individual assets require a recorded usable condition before reissue.

Customers manage their own loans. Venue reception may issue, receive, record condition, open a maintenance case and cancel unissued loans for that venue. Coaches have read-only access to relevant equipment. Venue admins and platform superadmins manage catalogue, stock, clearance and audit within their scope. Recounts, asset registrations and retirements require fresh authentication. Sales has no equipment role by default.

The service locks accounts, the optional linked booking resource, venue stock and coded assets in that order. State changes and audit events commit together. The eight original equipment models cover catalogue, stock, assets, loans, loan allocations, request replay, maintenance and audit. Migration `0002` adds a backfilled outstanding marker, enforces one outstanding allocation per asset, ties the marker to issue and return state, and makes commitment links mutually exclusive.

## Local data and verification

Run `seed_demo_equipment` through the isolated MySQL helper after the earlier synthetic coaching and attendance data. Fixtures use stable references and preserve the first run's timestamps and later operations. The racquet and marker cones cover the individual and bulk paths at Velocity Arena. [Production audit](../PRODUCTION_AUDIT.md#phase-4e-equipment-management-and-spin-viewer--13-december-2026)
