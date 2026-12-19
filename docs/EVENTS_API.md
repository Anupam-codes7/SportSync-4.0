# Sports events

Events reserve one existing facility at one venue for a half-open interval. Event categories are tournament, sports workshop, training camp, community sports event and sports demonstration. The browser routes are `/events`, `/events/:reference`, `/account/events` and `/staff/events`. The initial events are free.

| Method and path relative to `/api/v1/events/` | Use |
| --- | --- |
| GET `/` | Upcoming events with optional `q`, `sport`, `venue`, `category`, venue-local `date` and `offset`. Featured entries require staff configuration. |
| GET `/{event}/` | Published event detail, venue-local times and current capacity. |
| GET `/me/` | Own event registrations, including queue position, promotion and check-in. Supports `event` and `offset`. |
| POST `/me/register/{event}/` | Register or opt into the FIFO queue using `waitlist: true`. Requires an `Idempotency-Key` header. |
| PATCH `/me/{registration}/cancel/` | Cancel or withdraw an eligible owned registration. |
| GET / POST `/staff/` | Scoped schedule or creation of a draft. Draft requests can set `preview: true` to check facility availability without saving. |
| GET / PATCH `/staff/{event}/` | Venue roster and audit, or editing of the current draft. Supports exact participant `email` lookup, roster `status` and `offset`. |
| POST `/staff/{event}/lifecycle/` | Publish, change capacity, reconcile the waitlist, cancel, complete or archive. Requires the current revision. |
| POST `/staff/{event}/roster/{registration}/check-in/` | Record a physical check-in. |
| POST `/staff/{event}/roster/{registration}/cancel/` | Cancel an eligible registration with a reason. |

Private endpoints use verified sessions and the existing CSRF workflow. Customers see only their own registrations. Reception can read the venue roster, find a registered participant by email and perform physical check-in. Venue administrators manage the event, its capacity, participant cancellations and audit in their own venues. Event cancellation requires fresh authentication and a reason. Platform superadministrators have global scope. Coach and sales roles do not automatically receive access.

## Scheduling and attendance

An additive migration creates events, registrations, operational audit events and registration request records. The facility determines venue scope and the event stores its venue time zone. A draft does not allocate resources. Publishing revalidates the facility, sport, venue-local operating hours, closures, capacity and all three occupancy domains under the shared facility lock. Bookings and training use the same event interval query. Changes to venue or facility inventory that would invalidate scheduled events are rejected. Published schedules and facility assignments are fixed. Capacity changes must preserve confirmed registrations and stay within the facility limit. The maximum event interval is seven days.

Writes lock the affected accounts in ascending ID order, then the event. Scheduling and lifecycle changes also lock the facility. The queue's account set is checked again under the event lock, with a bounded retry if a participant joined while locks were being acquired. Booking, training and event enrolment all check existing confirmed customer commitments under the account lock. The database enforces one registration row per customer and event, and idempotency keys are scoped to the customer and operation intent. A cancelled customer can re-enter with a new request, retaining prior transitions in the audit.

Registration opens inclusively and closes exclusively, at or before the start. Customers opt into the waitlist when places are full. A cancellation or capacity increase promotes eligible customers by join time and registration ID, before the registration cutoff. Staff can also reconcile the queue before closing. Ineligible candidates are recorded and skipped. A closed queue remains historical, releases unpromoted entries at completion, and never holds places. Customers can cancel a confirmed place before the event starts or withdraw a waitlist entry while the event is scheduled.

Check-in requires a confirmed registration during `[startsAt, endsAt)`, and uses server time and the authorized venue actor. An individual check-in cannot be duplicated or removed by cancelling that registration. Event cancellation preserves check-in evidence and closes all unchecked active registrations. Its future occupancy is released in the same transaction. Completion is explicit and only available after the end. Completed and cancelled events can be archived. The private Athlete Progress Hub shows verified check-ins from explicitly completed events as a separate section. Training totals and achievements still use finalized training attendance.

Public and customer lists display up to 24 records per page. Staff lists and rosters display up to 30, and the administrator audit view shows the latest 40 records. The initial workflow uses individual registration, one facility and no assigned personnel resources. [Verification](../PRODUCTION_AUDIT.md#phase-4g-sports-events-and-participation--13-december-2026)
