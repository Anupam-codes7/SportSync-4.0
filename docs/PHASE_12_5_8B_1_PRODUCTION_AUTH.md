# Phase 12.5.8B.1 production authentication

## Architecture and policy

The Vite application uses relative API URLs. Vercel is the canonical browser origin and Render is the Django upstream. Existing Gunicorn and WhiteNoise configuration remains in place. Production identity is off by default and requires explicit activation with production settings, exact HTTPS hosts, a canonical CSRF origin and an MFA encryption key. Django Admin has a separate optional hostname. Local identity still requires DEBUG and an isolated runtime or test profile. Existing local mail, development GIS and synthetic commands retain that local guard. Private business workflows retain their existing gates.

Password sign-in uses the existing Django session and JWT grant flow independently of GIS. The Google Web client ID is optional. The existing token verifier, challenge binding, verified mailbox rules and fresh password proof for linking are retained. Gmail and Google-hosted Workspace enrolment can proceed via GIS under the existing proof rules. Third-party mailbox proofs, password registration, password recovery and email-based password addition are closed. The proof sender also refuses delivery outside local identity.

Django continues to enforce CSRF tokens and HttpOnly session and refresh cookies. The production CSRF cookie is also HttpOnly because the SPA receives the token from the bootstrap response and Admin uses a form token. Refresh keeps its Strict cookie, rotation and revocation. Privileged accounts still require MFA before authenticated activity or grant issuance. The AuthRateBucket limiter uses the socket peer for its IP bucket and retains applicable account buckets. Hosted ingress peers may share an IP bucket, which needs a load and availability check.

## Ingress and hosting

The API accepts the configured upstream Host and requires the exact canonical frontend Origin on unsafe browser requests. Admin and its MFA form use the separate configured Admin host and matching Origin or HTTPS Referer. Forwarded host and forwarded client IP are ignored. HTTPS forwarding accepts a single exact `https` value from configured socket-peer networks only. Enable this only when the ingress is exclusive and is confirmed to overwrite the header. TLS may also be supplied directly by the WSGI transport. API and Admin responses passing through the application use private no-store caching controls. Django protects redirect targets and the existing SPA keeps its same-origin redirect checks. [Django settings](https://docs.djangoproject.com/en/dev/ref/settings/)

Once separately authorized, put a scoped HTTPS external rewrite for `/api/*` and `/healthz/` before the existing route rejection in Vercel. Preserve browser Origin and Set-Cookie and configure the upstream to receive its own Host. Keep the static Vercel route rejection until concrete domains and routing are approved. Verify peer provenance, forwarding sanitization, cache bypass, cookies, CSRF, GIS authorized origin, real browsers and an independently restricted Admin ingress. The free no-domain topology has yet to demonstrate a usable distinct Admin hostname and verified proxy peer boundary. Leave Admin and production identity closed where the required controls cannot be demonstrated. [Vercel rewrites](https://vercel.com/docs/routing/rewrites)

## Environment and administrator procedure

| Variable | Requirement |
| --- | --- |
| `SPORTSYNC_PRODUCTION_IDENTITY` | Default `0`. Set `1` only in a separately authorized production environment. |
| `SPORTSYNC_DEBUG` | Off in production. |
| `SPORTSYNC_IDENTITY_APP_ORIGIN`, `SPORTSYNC_CSRF_TRUSTED_ORIGINS` | The same single canonical HTTPS frontend origin without a trailing slash or port. |
| `SPORTSYNC_PRODUCTION_API_HOST`, `SPORTSYNC_PRODUCTION_ADMIN_HOST`, `SPORTSYNC_ALLOWED_HOSTS` | Exact upstream DNS hostname, optional distinct Admin hostname, and the list of those backend hostnames. |
| `SPORTSYNC_TRUSTED_HTTPS_PROXY_NETWORKS` | Optional verified socket-peer CIDRs. The legacy boolean alone no longer establishes trust. |
| `SPORTSYNC_GOOGLE_PROD_CLIENT_ID` | Optional dedicated GIS Web client with the canonical frontend origin registered. |
| `SPORTSYNC_SECRET_KEY`, `SPORTSYNC_MFA_ENCRYPTION_KEY`, `SPORTSYNC_JWT_SIGNING_KEY` | Private backend secret and MFA key. A separate JWT key is optional. |
| `SPORTSYNC_DB_*`, `SPORTSYNC_DB_TLS_CA` | Dedicated MySQL profile and trusted CA file for remote hostname verification. |

Obtain explicit operator authorization and independently verify the intended administrator and dedicated mailbox. Record that decision in a private operator record. Verify the approved MySQL endpoint, schema, port, TLS identity and restricted Admin ingress. From a private interactive backend terminal, use the following template with approved values. The command checks the configured host and schema, MySQL 8.4, TLS verification mode and negotiated cipher before prompting for a password. It creates a new dedicated verified account and audit entry transactionally and refuses to promote an existing account.

```text
python manage.py bootstrap_production_admin --email APPROVED_MAILBOX --expected-host APPROVED_DB_HOST --expected-schema APPROVED_SCHEMA --confirm-verified-identity
```

Before allowing public traffic, use the restricted Admin login, confirm the password and enroll TOTP, then store the one-time recovery codes privately. Verify a new login requires MFA and rehearse the recovery procedure in an isolated environment. Retain the existing controlled `reset_privileged_mfa` procedure after independent identity verification and authorization. It removes the factor and API grants and invalidates sessions. Record authorization and completion without passwords, seeds, codes or credentials.

## Public-release audit

Redacted Gitleaks v8.30.1 flagged eight generic API key matches in the complete history and eight in the publishable working-tree snapshot. Both scans exited 1. The candidates are in `backend/accounts/tests.py` (1), `backend/commerce/test_refunds.py` (3), `backend/reservations/tests.py` (3) and `docs/fixtures/reservation-api.json` (1). Review fixture provenance before confirming classification. Staged scan exited 0 with an empty staging area. No suppressions or history changes were made. Expanded ignores cover common SQL dumps, local DB and key material. Existing ignored runtime files, mail, MySQL data and environments must stay excluded. Review release documentation for private topology and paths, and review real contact information, provider identifiers and large media before publishing.

Check redistribution rights per asset before public source release, particularly standalone Pexels media and share-alike requirements for Wikimedia derivatives. Validate notices and upstream terms for copied React Bits components and bundled dependencies and fonts. The [media register](../MEDIA_REGISTER.md) records existing credits and illustrates which placements use stock or illustrative artwork. Publication remains pending this audit.

## Verification

| Check | Exit | Observed result |
| --- | --- | --- |
| Workspace MySQL verification | 0 | MySQL 8.4.9 on loopback port 33084. Runtime and migration profiles target the isolated development schema, while the test profile targets `sportsync4_test`. The first verification exited 1 because the listener was stopped. The existing workspace-local launcher restored it. |
| `tools/local_mysql.py manage test test accounts config` | 0 | Final run had 58 passed, 0 failed and 0 skipped. Coverage includes local email isolation, password and GIS fixtures, linking, JWT, MFA recovery, production activation, origin, host, CSRF, cookies and operator provisioning. The first runnable suite had 56 tests and one old production Google host expectation failed (exit 1). Updated that expectation for the new ingress contract and reran. |
| Production `check --deploy` | 0 | Two expected staged HSTS warnings, no errors, against the isolated test profile. |
| Production `makemigrations --check --dry-run` | 0 | No model drift. |
| `npm run build` | 0 | TypeScript, client and server builds, and prerender succeeded. Bundler reported module directive warnings. |
| Playwright `auth.spec.ts jwt.spec.ts` | 0 | Six passed, zero failed and zero skipped in Chrome against the local Vite preview with fixture API routes. |
| Redacted Gitleaks | 1 history, 1 tree, 0 staged | Eight candidates per full scan. See public-release audit above. |
| `git diff --check` and `git diff --cached --check` | 0 each | No whitespace errors. Git emitted line-ending conversion notices. |

The administrator test checks the wrong-target rejection and creates a synthetic verified administrator in the isolated test schema with the hosted TLS validator mocked. It verifies that the password alone leaves the account at the MFA gate. Google tests use local signed fixtures and the Playwright tests mock GIS. Hosted connections and genuine third-party exchanges remain unverified.

## Next subphase and hosted validation

Phase 12.5.8B.2 needs an explicit production workflow policy and per-endpoint verification. The [Phase A gate inventory](PHASE_12_5_8A_DEPLOYMENT_INFRASTRUCTURE.md) identifies facilities and club publication/media, reservations and idempotency maintenance, coaching schedule/enrolment/attendance, membership and pass purchases, commerce tax and payment readiness, equipment, events, and venue-scoped dashboards and analytics. Test published real data, denial of synthetic or private resources, cross-venue permission checks, transactions and verified payments before enabling business APIs. Keep local seeds and simulated payment and tax paths local.

Hosted proxy validation, real GIS browser exchange, remote MySQL TLS and wrong-CA/hostname checks, separate Admin reachability, public email provider approval, and the professor's live verification remain pending. A hosted deployment and public release require separate authorization.

## Files and cost

Created `backend/config/identity_ingress.py`, `backend/accounts/management/commands/bootstrap_production_admin.py`, `backend/accounts/test_production_identity.py` and this report. Updated `backend/config/settings.py`, and the `security.py`, `proofs.py`, `google_credentials.py`, `google_views.py`, `test_google.py` and `management/commands/provision_identity.py` account files. Updated `.env.example`, `.gitignore`, `AUTH.md`, `DEPLOYMENT.md` and the checkpoint registers. Cost is **₹0**. See [Cost register](../COST_REGISTER.md).
