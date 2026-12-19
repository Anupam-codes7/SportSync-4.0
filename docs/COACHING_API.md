# Coaching and training catalogue API

All endpoints use `/api/v1/coaching/`. Public references are UUIDs. Staff forms use numeric IDs from the authenticated options and record responses. Public payloads contain professional information and catalogue links. Private endpoints use the existing verified Django session, CSRF headers for writes and the local identity release gate.

| Endpoint | Methods | Access and use |
| --- | --- | --- |
| `coaches/` | GET | Published coach directory. Filter by `q`, `sport` and `venue`. |
| `coaches/:reference/` | GET | Public coach profile and published programme assignments. |
| `programmes/` | GET | Published catalogue. Filter by `q`, `sport`, `venue`, `coach` and `level`. Sport and venue use slugs. Coach uses a UUID. |
| `programmes/:reference/` | GET | Public programme definition, coaches, venue and facilities. |
| `staff/options/` | GET | Scoped venues, sports, facilities and eligible existing coach accounts. |
| `staff/coaches/` and `staff/coaches/:reference/` | GET, POST collection, PATCH detail | Staff search by `q`, `venue` and `status`. Create with `accountId`, `displayName`, `experienceYears`, `primarySport` and `venues`. Supports `portrait`, `biography`, `philosophy`, `focus`, `specializations` and `qualifications` (objects with `title` and optional `issuer`). The detail includes scoped programme assignments. |
| `staff/programmes/` and `staff/programmes/:reference/` | GET, POST collection, PATCH detail | Staff search by `q`, `venue` and `status`. Create with `name`, `sport`, `venue` and `level`. Supports `description`, `objectives`, `audience`, optional positive `durationMinutes`, `coaches` and `facilities`. |
| `me/` | GET, PATCH | Active coach's own profile and scoped assignments. PATCH accepts only `biography`, `focus` and `philosophy`. |

Records default to draft. Staff change publication with a status PATCH. Archiving is terminal and preserves the saved relationships. A programme needs compatible venue, sport, coaches and any selected facilities. Publication also requires public catalogue relationships, published coach profiles and complete public copy. Unpublish or reassign dependent published programmes before unpublishing a coach. Archive or reassign current programmes before archiving a coach. Changing public catalogue visibility or revoking a coach role can remove a record from public discovery immediately.

Venue administrators may change shared professional fields only when they administer every assigned venue. On a shared profile, a venue administrator can submit a venue-only PATCH to replace assignments within their own scope. The server retains out-of-scope assignments. A new profile attached to a multi-venue identity requires an administrator covering all active coach grants or a platform superadmin. Profile assignments use existing coach grants. The coaching APIs do not grant identity roles.

The public React routes are `/coaches`, `/coaches/:reference`, `/programmes` and `/programmes/:reference`. Staff use `/staff/coaching` and coaches use `/account/coaching`, both linked from the existing account page.

Run `tools/local_mysql.py manage runtime seed_demo_coaching` with the workspace Python interpreter after the editorial sports and demo facility fixtures exist. The seed adds four deterministic demonstration profiles and four programme definitions to the existing demo venue. Seeded coach accounts have unusable passwords. The Playwright spec accepts `SPORTSYNC_COACHING_BROWSER_ADMIN`, `SPORTSYNC_COACHING_BROWSER_COACH`, `SPORTSYNC_COACHING_BROWSER_CANDIDATE` and `SPORTSYNC_COACHING_BROWSER_PASSWORD` for its two opt-in mutation workflows. Use dedicated local test accounts and an unused candidate name.

## Training batches and sessions

A programme is the catalogue definition. A batch groups related occurrences and retains its programme. Creating a batch fixes the programme's venue and sport for its history. A session records a facility, one or more compatible programme coaches, UTC instants, the venue-local date and time zone, and the staff actor and revision history.

| Endpoint | Methods | Access and use |
| --- | --- | --- |
| `staff/schedule/options/` | GET | Scoped programmes, eligible coaches, batches, venues, venue-local today and sports. |
| `staff/schedule/calendar/` | GET | Staff calendar or agenda. Required `date`, optional `days` of 1 or 7 and `venue`, `sport`, `status` filters. Sessions appear on their venue-local start date. |
| `staff/schedule/batches/` | POST | Create with programme numeric ID and `name`. |
| `staff/schedule/batches/:reference/` | PATCH | Rename an existing batch. |
| `staff/schedule/sessions/` | POST | Submit `batch`, `facility`, `coaches`, one to 24 distinct `dates`, `startTime`, `endTime`, optional `endNextDay` and an `action` of `preview`, `draft` or `publish`. |
| `staff/schedule/sessions/:reference/` | GET, PATCH | Read the session and revision history. PATCH requires `revision` and action `preview`, `edit`, `publish`, `cancel` or `complete`. Editing sends one date and the timing and resource fields. Cancellation requires `reason`. |
| `programmes/:reference/schedule/`, `coaches/:reference/schedule/` | GET | Up to 30 public upcoming sessions in chronological order. |
| `me/sessions/` | GET | Coach's own authorized upcoming and historical assignments, with up to 60 per group. |

Staff scheduling is available at `/staff/coaching/schedule`. Public programme and coach detail pages include upcoming sessions. The coach account includes upcoming, in-progress and historical assignments. Public and coach schedule responses omit staff cancellation notes and change history.

Drafts hold no resources. Scheduled sessions reserve the assigned coaches across venues and the whole facility for the half-open interval. A started session cannot be republished or rescheduled. Staff can cancel a draft or scheduled session with a reason. A scheduled session is only completed after it ends and a staff member confirms completion. An elapsed scheduled session stays scheduled until acted on. Cancellation releases availability and preserves the session and revision history.

Venue-local wall times must be valid and unambiguous. An overnight session must fit both days' effective facility hours. Maintenance applies in UTC across the entire interval. Staff scheduling applies no customer booking horizon, minimum notice, cancellation cutoff, slot grid or mandatory inter-venue travel buffer. The facility row coordinates training, reservations, scheduled sports events and supported inventory edits. Coach and account locks coordinate assignments across venues. Preview is advisory and publication rechecks every occurrence under the locks before committing. A stale revision or conflict returns HTTP 409. [Events API](EVENTS_API.md)

Run `tools/local_mysql.py manage runtime seed_demo_training` with the workspace Python interpreter to add weekday, weekend and historical fixtures to the existing synthetic programmes. The public catalogue remains distinct from enrolment, attendance and commercial policies.

## Session enrolment and waitlists

Verified, active customer accounts can enrol in eligible published upcoming sessions with a configured capacity. There is no training-specific membership restriction. Venue administrators may configure a positive seat limit up to the facility's configured participant capacity. A limit cannot be reduced below the confirmed count. Existing sessions begin with capacity unset.

| Endpoint | Methods | Use |
| --- | --- | --- |
| `sessions/:reference/` | GET | Public upcoming session and advisory capacity, confirmed count, remaining seats and waitlist state. |
| `training/sessions/:reference/` | GET, POST | Customer eligibility and own active record. POST with `action` set to `enrol` or `waitlist`. |
| `training/enrolments/`, `training/enrolments/:reference/` | GET | Own upcoming, waitlisted and historical enrolments, including promotion and waitlist position. |
| `training/enrolments/:reference/` | PATCH | Cancel or withdraw before session start, optionally with `reason`. |
| `staff/enrolment/sessions/:reference/` | GET, POST, PATCH | Scoped roster filtered by `q` and `status`, assisted entry with `action` and `customerId`, or configure `capacity`. |
| `staff/enrolment/sessions/:reference/lookup/` | POST | Rate-limited exact lookup of an eligible verified customer by `email`. |
| `staff/enrolment/sessions/:reference/enrolments/:enrolmentReference/` | PATCH | Staff cancellation with a recorded `reason`. |
| `me/sessions/:reference/roster/` | GET | Assigned coach's confirmed participant names and count. |

Admission and cancellation use an `Idempotency-Key` with 8–128 URL-safe characters. Repeating an accepted request returns the linked enrolment's current status, even after promotion or cancellation. Changing the request body or target with the same key returns HTTP 409. A request for a full session returns a conflict. Joining the waitlist requires a separate explicit action.

The account row serializes confirmed commitments with bookings and sports events. The session row serializes capacity, queue changes and scheduling. Enrolment writes lock the actor, customer and current waitlist accounts in primary key order before locking the session. A new queue entrant detected under the session lock causes a bounded fresh transaction. Seat release and capacity increases promote eligible waitlist entries by server timestamp and primary key. Promotion rechecks eligibility and conflicts with bookings, training and confirmed events. Waitlist entries do not hold a seat or block a customer time slot.

Cancellation releases a confirmed place. Whole-session cancellation closes all active entries and preserves their history. A confirmed enrolment blocks changes to session date, time or facility. Staff may cancel and create a replacement without transferring attendees. Waiting entries become visibly expired at session start. Session completion or the `expire_training_waitlists` management command records the expiry event.

Customer routes are `/training/sessions/:reference` and `/account/training` with per-enrolment details under the latter. Staff open `/staff/coaching/enrolments/:reference` from the schedule. Coach rosters sit under `/account/coaching/rosters/:reference`. Run `tools/local_mysql.py manage runtime seed_demo_enrolments` with the workspace Python interpreter for the local available, nearly full, full, waitlist and promoted fixtures.

## Attendance and smart check-in

Attendance is one decision per confirmed enrolment, with immutable workflow events and one finalization per session. An untouched confirmed enrolment is unmarked. The separate session completion action still applies. Customers see their own recorded statuses and venue-local check-in times. Attendance summaries count present and late as attended and exclude cancelled enrolments, even when their original evidence is displayed.

| Endpoint | Methods | Use |
| --- | --- | --- |
| `staff/attendance/` | GET | Scoped board. Filter by `venue`, `date`, `programme`, `sport` or `coach`. Desk mode shows today's scheduled venue-local sessions. |
| `staff/attendance/sessions/:reference/` | GET | Scoped timing, counts, roster or recent check-ins. Supports `status`. Administrators also receive audit history. |
| `staff/attendance/sessions/:reference/lookup/` | POST | Desk lookup by exact `email` or existing Athlete Pass `token`. Returns a confirmed enrolment match and a short-lived proof for an eligible check-in. |
| `staff/attendance/sessions/:reference/check-in/` | POST | Authorized desk confirmation with `enrolment` and lookup `proof`. |
| `staff/attendance/sessions/:reference/mark/` | POST | Assigned coach or venue-admin decision with `enrolments` and `status`. Presence applies to one participant. Absence and excused decisions can be recorded after the end in batches of up to 50. |
| `staff/attendance/sessions/:reference/corrections/:enrolment/` | PATCH | Administrator correction with `status`, nonempty `reason` and expected `revision` (zero if unmarked). Requires fresh password confirmation. |
| `staff/attendance/sessions/:reference/finalize/` | POST | Administrator finalization with fresh password confirmation. Submit `disposition` and `reason` when resolving unmarked participants or reviewing a cancelled session. An authorized repeat returns the original finalization. |
| `training/attendance/` | GET | Customer-owned attendance history and counts. |

The configurable local defaults open check-in 30 minutes before start, classify the first ten minutes after start as on time, and close at the scheduled end. The server uses UTC instants and returns venue-local timing. Check-in requires a scheduled session, active verified customer, eligible confirmed enrolment and an authorized venue actor. An Athlete Pass is optional. Its verifier supplies identity only, through the existing digest and entitlement checks. Verification never records attendance or increments the separate venue-entry counter. The desk accepts the existing verification code and exact-email fallback. Proofs bind the actor, session and enrolment. The check-in write revalidates eligibility, timing and duplicates.

Corrections preserve the original check-in timestamp and append the prior status, new status, reason and actor. Finalization on a completed session requires resolving every unmarked participant individually or explicitly as absent or excused with a reason. Cancelling a session with recorded attendance requires `attendanceDisposition: "retain_for_review"` in the schedule cancellation action. Its retained evidence can then be explicitly finalized with disposition `retain` and a reason. After finalization, only a venue administrator can explicitly amend a completed roster by including `amendFinalized: true` with the current revision, a reason and fresh authentication. The original finalization stays on record, and an amendment triggers achievement re-evaluation after commit. The ordered account locks precede the shared session lock. [Progress API](PROGRESS_API.md)

Reception opens `/staff/coaching/check-in`, venue staff use `/staff/coaching/attendance`, and coaches use `/account/coaching/attendance`. Each has a session detail route. Customers use `/account/training/attendance`. Run `tools/local_mysql.py manage runtime seed_demo_attendance` with the workspace interpreter to add a historical roster for existing synthetic participants. The fixture uses an unusable-password synthetic administrator as the audited review actor.
