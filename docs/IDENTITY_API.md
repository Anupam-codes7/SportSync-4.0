# Identity API · Phase 2.1D

Use relative paths under `/api/v1/auth/`, including trailing slashes. Requests use same-origin cookies. For every POST/PATCH send `Content-Type: application/json` and the latest `X-CSRFToken`. Use `{}` for empty requests. Start with `GET session/`, hold its masked CSRF value in memory and replace it with the login response value. Refresh after logout or a stale-CSRF response. Do not replay a failed mutation automatically. A 204 has no body. A 202 has no body except when Google sign-in requires mailbox proof. The API returns `Cache-Control: no-store`.

| Method and relative path | Body | Success and behavior |
| --- | --- | --- |
| GET `session/` | — | 200 `{ user, csrfToken, googleClientId, emailDelivery }`. Anonymous callers receive `user: null`. The client ID is null outside a configured localhost Google origin. |
| POST `register/` | `{ email }` | 202. Mailbox verification precedes account creation. Known, unknown and unavailable addresses get the same acknowledgement. |
| POST `email/resend/` | `{ email }` | 202. Same eligibility and limit as registration. |
| POST `email/verify/` | `{ token, password, firstName?, lastName? }` | 204. New accounts choose a password and may supply names. Legacy unverified clients provide their existing password and retain their profile. Sign in separately or refresh an existing session afterward. |
| POST `login/` | `{ email, password }` | 200 session payload with rotated session ID and CSRF. Correct credentials for a legacy unverified customer may yield `pending_verification`. |
| POST `logout/` | `{}` | 204. The old session is invalidated. |
| GET `profile/` | — | 200 `{ user }` for the verified signed-in account. |
| PATCH `profile/` | `{ firstName?, lastName? }` | 200 `{ user }`. Names can be cleared with empty strings. Email, roles and status are read-only here. |
| POST `password/forgot/` | `{ email }` | 202. Only an eligible verified customer receives reset instructions. |
| POST `password/reset/` | `{ uid, token, newPassword }` | 204. `uid` is a string. All previous sessions and outstanding reset proofs for the old password become unusable. Sign in again. |
| POST `reauthenticate/` | `{ password }` | 204 for a verified signed-in account. Fresh proof expires in five minutes and stays server-side. |
| GET `venues/<slug>/access/` | — | 200 `{ venueSlug, roles }` for a permitted venue. Platform superadmins can receive an empty local roles array. Inaccessible and unknown venues both return 404. |
| POST `google/challenge/` | `{ intent }` | 200 `{ nonce, expiresAt }`. The intent is `sign_in`, `verify_email`, `link`, or `add_password`. The nonce expires in five minutes and is single-use. |
| POST `google/sign-in/` | `{ credential }` | 200 session with rotated CSRF, or 202 `{ status: "verification_required" }` for a new third-party email address. Start signed out. |
| POST `google/verify-email/` | `{ token, credential }` | 200 session. Requires a new `verify_email` challenge and the same Google subject and email that requested the mailbox proof. Start signed out. |
| POST `google/link/` | `{ credential, confirm: true }` | 204. Requires a verified customer session, fresh password proof and a `link` challenge. A matched email never links a customer. |
| POST `google/unlink/` | `{}` | 204. Requires a verified customer session, a usable password and fresh password proof. |
| POST `password/add/start/` | `{ credential }` | 202 for a Google-only customer. Requires an `add_password` challenge and the currently linked Google subject. |
| POST `password/add/complete/` | `{ token, newPassword }` | 204 for the same authenticated account with valid mailbox proof. The proof expires in 30 minutes and is single-use. |

`user` contains a numeric `id`, `email`, `firstName`, `lastName`, `emailVerified`, `status` (`active` or `pending_verification`), `venueRoles` (array of `{ venueSlug, role }`), `isPlatformSuperadmin` and `googleLinked`. Role codes are `coach`, `sales_executive`, `receptionist` and `admin`. Signed-out and suspended requests have no user payload. Django enforces authorization separately.

| HTTP | Error codes |
| --- | --- |
| 400 | `invalid_request`, `validation_error` (with field messages), `invalid_proof` |
| 401 | `invalid_credentials`, `authentication_required`, `invalid_google_credential` |
| 403 | `csrf_failed`, `verification_required`, `google_not_allowed`, `fresh_proof_required` |
| 404 | `venue_not_found` |
| 405 | `method_not_allowed` with `Allow` |
| 409 | `google_identity_conflict`, `password_required`, `sign_out_required` |
| 413 / 415 | `invalid_request` for an oversized body, `unsupported_media_type` for a non-JSON request |
| 429 | `rate_limited` with `Retry-After` in seconds |
| 503 | `identity_unavailable` outside the approved local environment, `google_unavailable` when the provider is unconfigured or unavailable |

Each error has `{ code, message, fields? }`. Render validation field arrays and handle unknown or non-JSON network/infrastructure errors generically. Build verification from `/verify-email#token=…` and reset from `/reset-password#uid=…&token=…`. Scrub fragments from the address bar after capturing them in memory. Do not store authentication credentials in local storage.

[Synthetic JSON fixtures](fixtures/identity-api.json) cover frontend states. Tokens are placeholders. Keep the GIS button unavailable while the bootstrap client ID is null. Use the official popup from `https://accounts.google.com/gsi/client`, pass the challenge nonce to `google.accounts.id.initialize` and POST the callback credential through the same-origin Vite proxy. Keep it in callback memory only. Request a new challenge after a completed, expired or failed attempt.

`emailDelivery` describes the configured transport. `local_mailbox` means the file backend saves eligible messages to the ignored `.runtime/identity-mail` directory for the local operator. `email` presents the standard inbox instructions. Registration validates email syntax and requires possession of the mailbox through a single-use proof. Production delivery depends on the separately approved and verified mail configuration.

Google enrollment mail uses `/verify-email#token=…&method=google`. Capture and scrub the fragment, then ask the user to choose the same Google account again. No provisional user or linked identity is created before both proofs pass. Password addition mail uses `/account#passwordToken=…`. Refresh session state after linking, unlinking or adding a password. These operations rotate the current session and invalidate other sessions. See the [Google Console and restart instructions](IDENTITY_ARCHITECTURE.md#operator-setup).

## Local operations

The application serves `/login`, `/register`, `/verify-email`, `/forgot-password` and `/reset-password`. The protected `/account` dashboard includes profile, security and settings. Google-only password setup starts in Security. The mailbox link opens the same screen and is scrubbed immediately. If signed out, sign in to the account that requested the link and reopen it from the mailbox. Django remains authoritative for password eligibility and privileged-account restrictions. The dev-only `/lab/google` remains available. Authentication development uses `http://localhost:4174`, and the built preview uses `http://localhost:4175`. The server's configured mail origin controls where email links open.

Run Django with the documented isolated runtime profile. Dev messages are written under ignored `.runtime/identity-mail/`. They contain one-time links and should be treated as private. Set `SPORTSYNC_IDENTITY_APP_ORIGIN` to the local frontend origin if different from `http://localhost:4174`. Never derive email links from request host headers.

Use `tools/local_mysql.py manage runtime provision_identity create-superadmin --email <email> --confirm-identity` through workspace Python. It prompts for a password and creates a separate account after operator confirmation. Then use `grant --actor <superadmin-id> --user <id> --venue <slug> --role <role> --confirm-identity` to grant a verified account a venue role. The same command supports `revoke`, `suspend` and `reactivate`. Reactivation requires operator confirmation. The local shell operator is the trust boundary for these commands. Use `prune_identity_data` and Django `clearsessions` for routine expired-record cleanup. Legacy local Django admin accounts retain their admin access. Venue role grants carry only venue-scoped authority.
