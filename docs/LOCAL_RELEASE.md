# Local release and Phase 5 gates

## Phase 12 academic demonstration

Introduce SportSync as one system for finding a sport or venue, managing a free reservation and operating a club. The objectives are conflict-safe booking, scoped management, durable records and clear membership and payment history. Show React and TypeScript in the browser, Django and Django REST Framework in the API, and MySQL 8.4 as persistent storage. Use the [Django model and ER reference](DJANGO_ARCHITECTURE.md#verified-mysql-inventory) to show how an account, venue, facility and reservation relate. Explain that sports categories are a field and that clubs reuse venue records.

1. Open the local preview at `http://127.0.0.1:4174`. Browse a published sport and a labelled demo club. Open a facility and view the venue-local schedule.
2. Use a local synthetic athlete account. Demonstrate verification through the test mailbox when configured, then sign in, review a free booking, confirm it and open booking history. Show how a second reservation cannot occupy the same slot. Demonstrate cancellation before the deadline and rebooking.
3. Open a labelled demo programme and event. Show existing enrolment, waitlist or attendance data when a current fixture is available. In Memberships, show a published plan, a historical verified offline order and the Athlete Pass. Use only isolated synthetic transactions. Open private progress and account settings, then sign out.
4. Use a separate club owner account. Demonstrate the eight onboarding steps, save and resume, and submit the application. Switch to an independent platform evaluator with fresh proof for approval. Show the new public listing and the approved owner workspace. Present facility schedules, closures, staff, upcoming reservations and venue reports. Use the venue-scoped cancellation and membership version controls on synthetic records.
5. Open Django Admin at `http://127.0.0.1:8004/admin/` with an operator-provisioned fixture admin. Show a sport with a category field, a venue/facility, a reservation, training attendance and a masked payment or refund. Explain why lifecycle changes stay in the audited workflow rather than a Django admin form. Explain the distinct React platform-review role.
6. Show the controlled Google flow, application JWT rotation and evidence for replay rejection. Demonstrate genuine Google only after the exact origin and a test identity are configured. Close with migration and restore evidence, test limits and future production requirements. [Academic matrix](../ACADEMIC_COMPLIANCE.md) · [Audit](../PRODUCTION_AUDIT.md)

### Technical viva

| Question | Answer |
| --- | --- |
| How does React reach Django? | React sends relative /api requests. Vite proxies in development. Django URLs dispatch to views, serializers validate payloads, service transactions call the ORM, and MySQL persists records. |
| What prevents double booking? | The service locks the inventory row, checks overlapping commitments and schedules, and commits the reservation and idempotency record together. |
| How does one club stay separate from another? | Approved venue ownership and active grants scope queryset reads and writes. The server checks them even when identifiers are supplied directly to an API. |
| How does Google differ from the app JWT? | Django verifies the provider ID token and nonce first. SportSync issues its own access and refresh tokens. Rotation checks server-side grant state and a bound session. |
| What happens when plan pricing changes? | A replacement version carries the new terms. Existing orders and subscriptions retain the version and recorded price from their purchase. |
| Why preserve cancelled reservations? | Status, timestamp and reason retain the booking history and allow the slot to reopen. The owner action also records the responsible account. |
| What remains for public launch? | Approve hosting, TLS and cookie handling, real mail and Google, privileged MFA and recovery, managed backups, dependency advisory checks and monitoring. |

Phase 4 completes the local development sequence. The SportSync schema is the expanded Django/MySQL implementation. The original academic `sports_club` schema and legacy Django project remain separate.

| Original academic area | Current implementation |
| --- | --- |
| `member` | Verified customer identity and account profile |
| `staff` | Staff identity, venue role grants and six role-specific account views |
| `sport` | Published sport catalogue and venue/facility associations |
| `coach` | Coach profile, credentials, venue assignments and private assigned rosters |
| `membership` | Versioned plan, benefits and tax-inclusive price catalogue |
| `member_membership` | Subscription, renewal and Digital Athlete Pass lifecycle |
| `payment` | Membership order, independent verification, demonstration invoice and receipt, refund and reconciliation records |
| `facility` | Venue inventory, published schedule, holds and shared reservation allocation |
| `equipment` | Coded assets, bulk stock, free loans, physical returns and maintenance |
| `training_session` | Programmes, batches, coach and facility allocations, scheduled and completed sessions |
| `session_enrollment` | Verified customer seats, capacity and FIFO waitlists |
| `attendance` | Authorized desk check-in, coaching decisions, finalization, correction and evidence-backed progress |

## Local demonstration

1. Open the homepage, explore the published sports, venue and facility availability, and inspect a synthetic booking and its confirmation.
2. Open the membership catalogue, compare the tax-inclusive plans, and sign in with an existing synthetic customer with an eligible pass to show the pass and immutable issued invoice or receipt. Explain the recorded/verified payment distinction using the demonstration commerce workspace.
3. Browse an existing coach and programme, inspect an upcoming training seat or waitlist, and use a completed synthetic session to show finalized attendance and achievements. Use the assigned coach and reception workspaces for the operational view.
4. Explore the original equipment Spin Viewer, a loan or return record, and an upcoming or historical event. Show the distinction between event registration and verified check-in.
5. Open scoped dashboards and a venue analytics report. Compare period activity to current snapshots, download the matching aggregate CSV and inspect print preview. Use the approved demo accounts under the isolated profiles. Keep transactions synthetic.

## Phase 08 readiness

`GET /healthz/` and `HEAD /healthz/` report database readiness without exposing connection details. The endpoint returns 503 if the database check fails and sends no-store headers. Use a separate MySQL profile, a strong secret and explicit `SPORTSYNC_ALLOWED_HOSTS` with DEBUG disabled. Set `SPORTSYNC_CSRF_TRUSTED_ORIGINS` only for required exact HTTPS origins. Enable `SPORTSYNC_TRUST_PROXY_HTTPS=1` behind a trusted proxy that strips client-supplied forwarding headers. Check the final host's certificate, static delivery and access controls before rollout. Identity and administration retain their production gate.

The local command `python tools/local_mysql.py manage runtime seed_india_events` adds ten fictional city events to the isolated demo catalogue after the published sports have been loaded. The command preserves existing rows and recognizes its seeded events on subsequent runs.

## Production gate register

| Area | Local evidence | Outstanding production gate |
| --- | --- | --- |
| Identity and security | Verified local session, CSRF, role/venue isolation and fresh-proof checks. Google is partially verified with controlled provider evidence. | Approve privileged MFA, account recovery and operator recovery. Verify production OAuth, email delivery and sender configuration. Configure HTTPS, trusted origins, production cookies and session settings, and secret rotation. |
| Operations and data | Synthetic catalogue, occupancy, inventory, attendance correction and event lifecycle exercised locally. | Venue operator signs off venue details, facility schedules, coach information, verified equipment inventory, attendance corrections and event/check-in policies. Requires external data and operating approval. |
| Finance | Synthetic maker-checker allocation, refunds, reconciliation and operational reports verified locally. | Approve settlement and independent review responsibilities, evidence retention, issuer and tax configuration, and obtain a qualified review of invoice and credit-note requirements. |
| Infrastructure | Isolated development and test database verified locally. | Approve the deployment architecture and production database configuration. Rehearse backup, restore, rollback and incident recovery. Establish monitoring and logging. |
| Release quality | Browser layout, motion, sample accessibility and local query/bundle checks completed or partially verified as recorded in the audit. | Run the release-wide accessibility assessment and deployed performance checks, including production devices and network conditions. |

Recommended Phase 5 sequence is to settle identity, data and finance ownership first, define the release environment and rollback plan, rehearse database restore and operator handoffs, complete accessibility and performance acceptance on the release candidate, then request explicit rollout approval. [Verification and limitations](../PRODUCTION_AUDIT.md#phase-4j-integration-reconciliation-and-stabilization)
