# Phase 2.1A · Identity architecture and frontend handoff

Phase 2.1A audited `743d64f` and proposed the architecture below. The implemented email/password, venue and Google contracts and account routes are in the [identity API](IDENTITY_API.md). The operator verified live Google sign-in through the development popup lab. Phase 2.1E–F delivered the public authentication screens, and 2.1G delivered the athlete account dashboard. The comprehensive security audit follows in 2.1H.

### Phase 2.1B–C decisions

- Keep the existing case- and accent-insensitive email unique index. Trim and lowercase incoming email, require exact normalized spelling for authentication and mail eligibility, and preserve stored records. No legacy email was automatically verified. A legacy customer verifies mailbox ownership and the existing password before getting protected access.
- Use database sessions with absolute limits of seven days for customers and eight hours for privileged users, plus 15 minutes of privileged inactivity. Fresh password proof lasts five minutes. Reset and policy changes invalidate earlier sessions. Verification and reset proofs are random, digest-only at rest, single-use and valid for 24 hours and 30 minutes respectively. The reset proof uses the user session hash to invalidate sibling links under a MySQL row lock.
- Use atomic MySQL fixed-window counters with HMAC-derived source and account keys, and apply password login limits to Django admin sign-in too. The app uses the socket address and does not trust a forwarded client IP. A production proxy needs a trusted source-address contract and an enumeration-resistant asynchronous mail path before launch.
- The local file backend and operator-only CLI are available through the isolated local profile. Scope grants and account status changes use an active verified superadmin actor, administrative audit entries and session generation changes. The production identity and admin routes are closed pending privileged MFA/recovery policy, approved origin, email delivery and deployment hardening. Google endpoints start at 2.1D.

## Existing architecture

- Django uses `AUTH_USER_MODEL = "accounts.User"`. The model extends `AbstractUser`, removes the username and uses a required unique email for login. The manager trims input and normalizes the domain. Existing fields provide first/last name, active status, staff and superuser flags, groups and permissions. The first accounts migration has applied. The development email column uses `utf8mb4_0900_ai_ci`, so database equality is case- and accent-insensitive.
- `catalogue.Venue` has a unique slug, name, IANA time zone and many-to-many relation to `Sport`. Sport slugs are unique and the catalogue indexes publication/order. The catalogue migration has applied. There is no user-to-venue relation, provider identity, verified-email field or membership entitlement.
- Django admin uses the existing auth stack. Middleware includes sessions, CSRF and authentication. The built-in model backend and database sessions apply by default. Sessions are HttpOnly and non-debug mode enables Secure cookies and HTTPS redirect. DRF defaults permissions to `IsAuthenticated` and uses its default session and basic authenticators. The two published catalogue views opt into `AllowAny`. Only catalogue endpoints are wired at `/api/v1/`.
- React Router provides the homepage, catalogue, sport details, fallback and dev-only lab routes. Catalogue clients use relative `fetch` calls through Vite's `/api` proxy to Django. Theme preferences use local storage. There is currently no session bootstrap, auth client or account route guard.
- Django reads its secret and optional debug/allowed-host values from the environment. Database settings come from `SPORTSYNC_DB_{NAME,USER,PASSWORD,HOST,PORT}` or a private ignored local profile. MySQL 8.4.9 verification connected to runtime and migration profiles on `sportsync4_dev` and the separate `sportsync4_test` profile at loopback port 33084. Read-only checks confirmed accounts, catalogue, auth and session migrations. MySQL80 was running.
- Existing Django tests cover published catalogue filtering/sorting and an authenticated admin edit becoming visible publicly. Public browser tests cover catalogue and accessibility behavior. Account-specific CSRF, deactivation, provider linking and venue isolation have no existing regression coverage.

## Recommended implementation

Use Django email/password authentication and database-backed sessions for both sign-in methods. Give the new account API session-only authentication with explicit Django CSRF protection on every unsafe request, including anonymous registration, login, recovery and Google exchange. DRF's session check alone does not cover anonymous requests. Use Django password validation, hashing, login rotation and logout flushing. Require HTTPS, host-only Secure cookies in production, HttpOnly session cookies and SameSite=Lax. Use an exact same-origin deployment and check browser Origin through the local proxy. Trust proxy TLS headers only behind a controlled proxy. Mark account responses `Cache-Control: no-store`. Configuration and CSRF failures should use the JSON error contract. [Django CSRF reference](https://docs.djangoproject.com/en/dev/ref/csrf/) · [Deployment checklist](https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/)

Start email/password registration with an email-only request. A recipient follows an expiring, one-time verification link and sets their password in that verified flow. This avoids activating a password set by someone who merely typed the recipient's email. Keep duplicate registrations and recovery requests externally indistinguishable. Use Django's password reset machinery with short expiry and serialize consumption against the user row so replay or simultaneous use cannot reset twice. Existing verified Google-only users may add password access from an authenticated account with verified mailbox proof. Send mail from configured canonical application URLs. Keep proof out of logs, analytics and referrers, and scrub it from browser history after capture. Prefer a URL fragment for the SPA proof, followed by an explicit CSRF-protected POST. Rate-limit start and completion by source and account identifier. Configure an approved production mail path before enabling registration or recovery there. Local development can use Django's file email backend in an ignored private directory.

### Proposed persistence

| Existing or proposed record | Purpose and constraints |
| --- | --- |
| `accounts.User` | Retain ID, email, names, password and `is_active`. Add nullable `email_verified_at`. Treat pending verification separately from suspended/disabled and gate account capabilities accordingly. Stage legacy handling explicitly. Preserve existing IDs, hashes and staff access, and do not mark legacy emails verified without evidence. |
| `ExternalIdentity` | Foreign key to User, provider, verified subject and creation time. Enforce unique `(provider, subject)` with case-sensitive subject equality and unique `(user, provider)` for one Google identity per account. Use the verified subject as the stable key. |
| `VenueRoleAssignment` | Foreign keys to User and Venue, enumerated role and active state, unique `(user, venue, role)`. Track grant/revoke actor and time. Add an index for venue/role lookups. Evaluate active grants on each protected request. |
| One-time proofs | Store only digests of random email/action and Google challenge values, expiry, purpose and consumption state. Bind Google proof to current browser session, intent and target user where applicable. Use row locking or a conditional update for atomic consumption. Define expiry cleanup and retention. |

Define one email policy for registration, login, Google conflicts and reset. Reuse Django normalization and explicitly align lookup and uniqueness with the deployed MySQL collation. Verify legacy compatibility and collisions before any normalization or collation migration. Apply uniqueness transactionally and handle concurrent conflicts. Avoid provider-specific alias folding.

### Roles and scopes

| Role | Initial authority |
| --- | --- |
| Visitor | Anonymous access to published discovery and account entry. |
| Registered client | Verified active account with self-only profile access and later self-service booking as policy permits. |
| Member | Registered client with a current commercial entitlement from the Phase 3 membership model. No staff authority. |
| Coach | Assigned venues and own assigned coaching work when those features ship. |
| Sales executive | Assigned-venue leads and sales workflows when available. |
| Receptionist | Assigned-venue front desk and booking workflows when available. |
| Admin | Assigned-venue management and explicitly delegated capabilities. No global permission or promotion by default. |
| Superadmin | Explicit global operator access, provisioned by a controlled path. |

Server permissions filter lists by authorized venues and resolve details and writes against the resource's actual venue and owner. Apply separate checks for each action. Guessed object IDs and input venue values confer no access. A frontend guard only controls navigation. Keep Django `is_staff` and Django model permissions for admin-site access and `is_superuser` for exceptional Django-wide operations. Venue roles do not set either flag. Provision venue staff and platform superadmins through an audited operator workflow with out-of-band identity confirmation. Public sign-up starts with zero staff grants and zero paid entitlements. Phase 2.1 should restrict Google linking/sign-in and self-service recovery for privileged accounts. Approve a separate, audited operator recovery process and MFA/step-up policy before exposing privileged access in production. Revoke active sessions on suspension, credential compromise and privilege changes, or require a new appropriately authenticated session before any privileged action.

## Google Sign-In

Choose Google Identity Services' official button in popup mode with the JavaScript credential callback. A server-side OIDC authorization-code flow would add credential exchange, redirect and client-secret configuration. The GIS callback is sufficient for sign-in only. Issue a short-lived, one-time server nonce for each attempt and supply it to GIS. POST the returned credential from JavaScript to the same-origin Django endpoint with the Django CSRF header. Google-managed form POST and its `g_csrf_token` contract are a different integration.

Use a maintained verifier such as Google's `google-auth` to verify Google's signature using cached rotating keys, expected audience, issuer and expiry. Require a matching nonce, a non-empty verified `sub` and a usable verified email for first enrolment. Consume the challenge atomically. Treat existing sign-in by subject independently of changes to the provider email. Use bounded network timeouts and fail closed on a verification error. Exchange the Google credential for the Django session only. Keep credentials transient in browser memory and out of storage, logs, URLs and API responses. No Google API access or refresh tokens are needed. [Google JavaScript API](https://developers.google.com/identity/gsi/web/reference/js-reference) · [Server verification and email authority](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)

For a new subject and unused email, Google registration immediately records verified email only for Google-authoritative addresses (verified Gmail or Workspace). Other verified addresses require both SportSync mailbox verification and a fresh credential for the same Google subject. This flow creates no provisional account or address reservation. On an email match, leave both identities unchanged and ask the person to sign into their existing account. Explicit linking requires fresh password proof, a Google credential bound to a link-intent challenge and explicit confirmation. Reject a subject owned by another user and resolve races with uniqueness constraints. Unlinking requires a usable password and fresh password proof. Google-only customers can add a password using their linked subject and a fresh mailbox proof. Privileged accounts cannot sign in or link with Google. [Google server verification](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)

### Operator setup

1. In Google Cloud Console, open the project picker and select **New Project**. Create or select a SportSync development project. In **Google Auth Platform**, select **Get started** if prompted. Under **Branding**, enter SportSync, user support email and developer contact email. For the separate production project, enter the approved owned domain, homepage, privacy policy and terms if available. Complete domain and brand verification if required.
2. Under **Audience**, choose **External** for public client accounts. Keep development in **Testing** and add designated test users under **Test users**. Review publication status before release. Under **Data Access**, keep sign-in to `openid`, `email` and `profile`.
3. Under **Clients → Create client**, choose **Web application**. Create a development client and authorize `http://localhost` and `http://localhost:4174`. Add `http://localhost:4175` if testing the production build locally. Use those browser origins consistently through the Vite proxy. Django's loopback API port is not a browser origin for the button.
4. Create a separate production web client and authorize the exact approved HTTPS frontend origin when assigned. Leave **Authorized redirect URIs** empty for the popup callback. No client secret is required by this design.
5. Save the development **Client ID** with the local launcher below, or set `SPORTSYNC_GOOGLE_DEV_CLIENT_ID` in the launch terminal to override it. Keep the production ID separately under `SPORTSYNC_GOOGLE_PROD_CLIENT_ID`. The production slot is reserved while the release gate is closed. No client secret or service account key is needed. Do not commit environment settings. Before release, verify GIS CSP allowances, popup behavior and FedCM against the approved HTTPS origin. [Google console and web setup](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid)

Use PowerShell from the repo root. Leave the existing isolated MySQL running. Stop the existing SportSync Django server in its terminal with Ctrl+C before restarting it. For a detached server, identify its listener with `netstat -ano -p tcp | Select-String '127\.0\.0\.1:8004\s+\S+\s+LISTENING'`, confirm the PID belongs to this project's Django server, then stop that PID. Keep an existing Vite server that already uses the committed proxy settings.

```powershell
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
& ./.venv/Scripts/python.exe tools/local_mysql.py verify
& ./.venv/Scripts/python.exe tools/local_mysql.py manage migrate migrate
& ./tools/start_identity.ps1 -ConfigureGoogle
& ./tools/start_identity.ps1
```

The first launcher command prompts for the development Client ID and saves it under ignored `.runtime` configuration. Run the second command on subsequent restarts. It verifies the isolated MySQL profiles, refuses an occupied port and starts one Django process without the reloader. The mail-link origin defaults to `http://localhost:4174`.

In a second terminal from the repo root:

```powershell
Set-Location frontend
npm.cmd run dev -- --port 4174 --strictPort
```

Open `http://localhost:4174/login` for the account entry UI or `http://localhost:4174/lab/google` for the diagnostic button. Use an allowed test account. For third-party email, open the verification link in the ignored local mail file and choose the same Google account. Existing email/password customers link explicitly through **Account → Security**. Use `localhost` consistently for browser requests and cookies. Django's private upstream stays at `127.0.0.1:8004`. Vite preserves Host and supplies the local popup opener/referrer policy. Preview at `http://localhost:4175` supports the same-origin API when that origin is authorized. The lab itself is dev-only. [Google web setup and browser policies](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid)

For the outstanding live UI check, sign in through `/login`, refresh `/account`, sign out and sign in again. In a separate verified password test account, open **Account → Security**, connect an unused Google test identity after confirming the password, then disconnect it and verify the password still signs in. For a Google-only test customer, request password setup in Security and reopen the local mailbox link while signed in to the same account. Add a password and confirm the new sign-in method works. The operator performs these Google steps.

## Frontend handoff

Use the [implemented API and fixtures](IDENTITY_API.md) for request shapes, CSRF, session lifecycle and error responses.

Proposed public routes are `/login`, `/register`, `/verify-email`, `/forgot-password` and `/reset-password`. Put the verification proof in `/verify-email#token=…` and reset proof in `/reset-password#uid=…&token=…`. The protected `/account` includes profile, linking and password addition, with its mailbox link returning to `/account#passwordToken=…`. Forgot-password applies to verified non-privileged accounts with usable passwords. Preserve same-origin approved return paths and avoid redirect loops while session bootstrap is pending. Keep the official GIS interface, Velocity Blue, existing typography and dark/light/system, and use the split-screen layout in DESIGN.md. Use labelled fields, appropriate autocomplete, focusable error summaries, keyboard navigation and reduced-motion static text. Email registration, password recovery and password sign-in remain usable when Google is unavailable.

## Implementation order and approval decisions

1. **Operator** approves this architecture, the role/recovery policy and the provisional-account, proof expiry and session lifetimes. Establish the permitted mail delivery path, production origin and privileged MFA/step-up gate. Create the development Google client when ready.
2. **Codex** implements additive migrations after auditing legacy accounts and email equality, then implements scoped permissions, session/CSRF/profile and email proof endpoints. Add Google verification, explicit link and operator provisioning paths. Publish frozen request/response fixtures and run isolated MySQL security regressions.
3. **Gemini** implements only the React authentication pages, route guards, frontend client and original creative interactions through manually executed PowerShell commands in VS Code. Use the frozen fixtures first, then the local Django API. Keep backend authorization and schema decisions with Codex.
4. **Codex** integrates and verifies the combined build. Exercise anonymous CSRF, session rotation/revocation, mailbox proof replay and account enumeration controls, Google wrong-audience/issuer/expiry/nonce cases, email-match and cross-user linking rejection, duplicate/race handling and cross-venue denials. Use controlled provider fixtures and the approved development client for the real GIS browser run. Check keyboard, responsive themes, reduced motion and the public regression suite before closing 2.1.

Open decisions are legacy email-verification treatment and collation policy, proof/session TTLs and rate-limiting storage, staff provisioning and MFA/recovery operations, durable mail delivery within the approved budget, and the production origin. Dependency licence, Python 3.15 compatibility and Google reachability need confirmation during implementation. No external account or production email setup occurred during this audit.
