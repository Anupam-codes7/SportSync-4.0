# SportSync authentication and health APIs

Use the same HTTPS origin for the web UI and API in an approved production environment. Local examples use the existing Vite proxy.

| Method and route | Request | Success |
| --- | --- | --- |
| `GET /api/v1/auth/session/` | Browser cookies if available | User or null, CSRF token, Google client ID when configured, and a JWT-active flag for upgraded sessions |
| `POST /api/auth/google/challenge/` | CSRF, JSON `{"intent":"sign_in"}` | One-time nonce and expiration |
| `POST /api/auth/google/` | Browser session, CSRF, JSON `{"credential":"<Google ID token>"}` | Session and application access token plus refresh cookie, or 202 when a separate mailbox proof is required |
| `POST /api/v1/auth/login/` | CSRF and JSON email/password | Existing session response plus JWT access and refresh for verified accounts |
| `GET /api/auth/me/` | Bearer access JWT or authenticated Django session | `{"user":{...}}` with current account and role fields |
| `POST /api/auth/token/refresh/` | Authenticated Django session, refresh cookie, CSRF, JSON `{}` | `{"accessToken":"<application access JWT>"}` and rotated cookie |
| `POST /api/auth/token/verify/` | JSON `{"token":"<application access JWT>"}`. A caller with a session includes CSRF. Privileged verification needs that session. | `{"valid":true}` |
| `POST /api/auth/logout/` | CSRF and JSON `{}` | 204, revoked grant and cookie cleared |
| `GET /api/health/` | Public | `{"status":"ok"}` independently of the database |
| `GET /api/health/database/`, `GET /healthz/` | Public | `{"status":"ok"}` or 503 `{"status":"unavailable"}` |

The UI retains `/api/v1/auth/google/sign-in/`, `/api/v1/auth/google/challenge/` and `/api/v1/auth/logout/` as equivalent routes. The existing verified link, unlink, email and password endpoints remain under `/api/v1/auth/`. The browser obtains its CSRF value from the session response and sends it in `X-CSRFToken` on protected writes, including refresh.

Send `Authorization: Bearer <application access JWT>` for private requests. Cookies are also required for privileged actions and for mutations. Each workflow still checks roles, ownership and venue membership. A Google ID token is accepted by the Google workflow only.

Invalid, expired or revoked JWTs produce an authentication failure. CSRF and insufficient authorization return 403. Unavailable records may return 404. Refresh replay returns 409 `refresh_rotated` without changing the winner’s cookie. Account-link conflicts also use 409 with a distinct error code. JSON validation and method errors return 400, 415 or 405 as applicable. Throttled responses return 429 and a retry hint. Private responses are uncached. Authentication responses use DRF’s error format or the existing `code` and `message` API format according to the endpoint.
## Phase 11 club marketplace

Paths below are relative to `/api/v1`.

| Method and path | Scope |
| --- | --- |
| `GET /clubs/` | Published directory. Supports `q`, `city`, `locality`, `sport`, `type`, `offset` and `limit`. |
| `GET /clubs/{slug}/` | Published public profile and paginated facilities, including regular hours and existing sport data. |
| `GET /clubs/media/{uuid}/` | WebP image. Public visibility follows the club and facility. Private previews require the verified applicant or a platform administrator. |
| `GET, POST /club-owner/applications/` | List or start applications for the verified caller. |
| `GET, PATCH, POST /club-owner/applications/{uuid}/` | Read, save a draft, or submit. Writes use the current `version`. Each draft facility accepts date-specific closures, maintenance and special hours in `exceptions`. |
| `POST /club-owner/applications/{uuid}/media/{slot}/` | Multipart `image` and `alt`. Slots are logo, cover or a saved draft or live facility reference. |
| `GET, PATCH /club-owner/workspaces/{slug}/` | Read owner inventory, staff and upcoming reservations, or update the public profile and sports. |
| `POST /club-owner/workspaces/{slug}/facilities/` and `PATCH /club-owner/workspaces/{slug}/facilities/{facility}/` | Create or edit a facility and regular hours. |
| `POST /club-owner/workspaces/{slug}/facilities/{facility}/closures/` | Save special hours, a closure or all-day maintenance. Existing commitments are checked. |
| `POST /club-owner/workspaces/{slug}/staff/` | Grant or revoke an eligible venue role, with fresh password proof. |
| `POST /club-owner/workspaces/{slug}/reservations/{reference}/cancel/` | Approved owner of the reservation’s venue. Send a non-blank `reason` of up to 200 characters. The existing cutoff applies. A repeat returns success with the original cancellation retained. |
| `GET, POST /club-owner/workspaces/{slug}/membership-plans/` | List scoped plan terms or publish a first version. Create sends a UUID `creationId` and `terms`. Retrying the same request retains a single plan. |
| `PATCH /club-owner/workspaces/{slug}/membership-plans/{plan}/` | Send the current `version` and replacement `terms`. Send `terms: null` to deactivate. Foreign and global plans are inaccessible and a stale version returns 409. |
| `GET /club-review/` and `GET, POST /club-review/{uuid}/` | Platform-only queue and decisions. Actions are `review`, `changes`, `reject`, `approve`, `suspend` and `reinstate`. Decisions use the current version and fresh password proof. |

The protected routes retain the existing session, CSRF and JWT workflow rules. The account response now exposes `hasClubWorkspace` and `canActAsAthlete`. Booking uses the existing `/reservations/` API and idempotency key. Venue references in public facility responses can now include city and locality.

Membership `terms` contain `name`, `summary`, `description`, `acceptsNewPurchases`, `prices` and `benefits`. Prices pair a monthly or annual `interval` with INR `amountMinor` in paise. Benefits use existing catalogue `kind` and `status` choices, plus `name`, `description` and nullable `discountBps`. Planned discounts remain descriptive of future capabilities. Publishing or deactivating affects future offers. Existing orders and subscriptions retain their original terms and state. Offline checkout and payment verification keep their existing eligibility gates.
