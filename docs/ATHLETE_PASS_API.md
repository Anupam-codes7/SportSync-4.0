# Digital athlete pass architecture and API · Phase 3F

Digital athlete passes bind an active, email-verified non-privileged customer account to their currently active `Subscription` (`memberships.0003_athletepass`). Pass eligibility is derived server-side in real time from `is_subscription_active(...)` and never trusted from client state.

## Persistence and security invariants

| Model | Ownership and integrity |
| --- | --- |
| `AthletePass` | Unique 35-character `PASS-` reference, foreign keys to `Subscription`, `User`, and optional `Venue` matching `subscription.venue`, SHA-256 `token_digest` (`unique=True`, digest-only at rest), non-secret `token_preview` suffix, lifecycle `status` (`active` or `revoked`), one-to-one `rotated_from` chain link, revocation audit fields (`revoked_at`, `revoked_by`, `revocation_reason`), and verification counters (`last_verified_at`, `last_verified_venue`, `verification_count`). |

- **Digest-only credential storage:** Verification tokens are derived via `salted_hmac` and hashed with SHA-256 into `token_digest`. Raw tokens are never persisted in MySQL and `token_digest` is excluded from `AthletePassAdmin`.
- **Real-time subscription coupling:** Any suspension, cancellation, or half-open UTC expiry (`ends_at <= now`) of the underlying `Subscription` immediately invalidates the pass without waiting for a background job.
- **Rotation and revocation:** Rotating an active pass atomically revokes the prior pass (`revocation_reason: "Rotated by athlete"`), mints a replacement linked via `rotated_from`, and rejects the old token immediately. Platform superadmins and scoped venue admins can revoke passes with an audited `LogEntry`.

## Customer and venue-staff REST routes

All routes sit under `PRIVATE_API_PREFIXES`, require an active, email-verified session, and return `Cache-Control: no-store`. Unsafe `POST` endpoints enforce Django CSRF protection and atomic MySQL rate limits.

| Method and path | Audience and contract |
| --- | --- |
| `GET /api/v1/passes/current/` | Verified customer. Optional `venue` slug query parameter. Returns `{ pass, hasActivePass: true }` (issuing the active pass on first access for an active subscription) or `{ pass: null, hasActivePass: false }` when no active membership exists. |
| `POST /api/v1/passes/{reference}/rotate/` | Verified customer owner of `PASS-[0-9A-F]{30}`. Atomically revokes the current active pass and returns `{ pass }` with a newly minted verification token. Cross-account or unknown references return HTTP 404 (`pass_not_found`). |
| `POST /api/v1/passes/verify/` | Verified venue staff (`receptionist`, `admin`, `coach`, `sales_executive`) assigned to `venueSlug` or active verified platform superadmin. Accepts `{ token, venueSlug }` and returns `{ valid, reason, message, venue, pass? }`. Unauthorized callers or hidden venues return HTTP 404 (`venue_not_found`). |

| Verification outcome (`reason`) | `valid` | Meaning |
| --- | --- | --- |
| `valid` | `true` | Active pass, active verified customer, active subscription, and matching venue scope (or global pass). Increments `verificationCount` and updates `lastVerifiedAt`. |
| `pass_not_found` | `false` | Submitted token digest does not match any issued pass. |
| `pass_revoked` | `false` | Pass was rotated by the athlete or revoked by an administrator. |
| `account_inactive` | `false` | Customer account is disabled or lacks verified email. |
| `subscription_expired` / `subscription_suspended` / `subscription_cancelled` | `false` | Underlying subscription is no longer active at verification time. |
| `venue_scope_mismatch` | `false` | Pass is scoped to a different venue than `venueSlug`. |

Phase 4D reuses the verifier in the attendance desk for optional identity lookup. That path uses the same venue, customer, rotation and subscription checks and leaves the venue-entry counter unchanged. A confirmed session enrolment, an authorized desk action and the server's check-in window determine attendance separately. [Attendance API](COACHING_API.md#attendance-and-smart-check-in)
