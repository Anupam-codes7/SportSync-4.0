# Phase 12.1 · Academic and production readiness

**Local academic demonstration available. Public deployment blocked.** The approved UI, local Google configuration and development database were preserved. The owner reports completing genuine Google sign-in with an authorized local account. Automated identity coverage uses controlled provider responses and isolated MySQL. Public Google sign-in, mail delivery and hosting require an approved production environment. Expenditure was **₹0**.

## Academic compliance and schema

The professor’s original wording and reference schema could not be located. The 16-item [repository compliance matrix](../ACADEMIC_COMPLIANCE.md#phase-12-revalidation) is the available record. It maps each item to implementation evidence, verification and corrective work. It cannot establish formal equivalence with the original brief. The [API reference](../API_DOCUMENTATION.md), [identity architecture](IDENTITY_ARCHITECTURE.md) and [database architecture](DJANGO_ARCHITECTURE.md) cover the React and Django integration, REST APIs, registration and recovery, application JWTs, provider authentication, scoped CRUD, ORM relationships, input validation and error handling.

Live introspection of the isolated MySQL 8.4.9 development database reproduced the checked-in [inventory and ER diagrams](DJANGO_ARCHITECTURE.md#verified-mysql-inventory). There are 16 installed apps, including nine domain apps with 67 model classes, six Django contrib apps and Django REST Framework. There are 76 domain tables including nine implicit joins and seven framework tables. MySQL reports 83 primary keys, 172 foreign keys, 104 unique constraints, 148 checks and 337 physical indexes across 83 InnoDB tables. Foreign keys and uniqueness determine one-to-many and one-to-one cardinalities. Join tables implement many-to-many relationships. Venue permissions, write transactions and row locks enforce application rules spanning records. The regenerated ER inventory matched the checked-in file byte for byte. [Physical index export](../.runtime/phase12-1-indexes.csv)

## Platform administration and role coverage

The platform admin now lists users, including athlete accounts, venue assignments, achievement rules and awards in verified-superuser read-only views. The user view uses an explicit field allowlist. Sensitive grants, proof records and provider identifiers have no model admin. Sports use a category field and clubs use venues with ownership and audited applications. Existing inventory views cover sports, facilities and venues. The operational admin covers equipment, club applications, reservations, training, memberships, payments and events. Core workflow writes remain in their application services. Award evidence stays in the private application workflow.

| Role | Permitted scope | Boundary |
| --- | --- | --- |
| Athlete | Own bookings, membership, training and progress | Other athlete records and staff operations are forbidden |
| Coach | Own coaching details and assigned training | Venue management and commerce permissions are separate |
| Reception | Assigned venue reservations and reception workflows | Other venues and privileged changes are forbidden |
| Club owner | Own venue inventory, eligible booking cancellation and versioned membership plans | Other clubs, stale writes and unauthorized platform operations are denied |
| Platform administrator | Verified staff superuser access to platform records and approved inventory mutations | Staff status alone is insufficient. Audit and transactional records use read-only views |

## Identity, email and security

Django validates Google ID token signature, allowed issuer, expected audience, expiration, verified email and stable subject. The server binds a one-time nonce to the session and intent and handles account creation and linking through the established identity workflow. Application JWTs use short-lived access tokens and revocable grants with refresh rotation and replay handling. Session restoration and logout are covered by browser and backend tests. Development and production Google IDs use separate settings. [Google token verification guidance](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token) · [Implementation reference](../AUTH.md)

Production settings require explicit hosts, a strong secret and dedicated MySQL credentials. Session writes retain CSRF protection, the application grants no general cross-origin CORS access, and production uses HTTPS redirects, secure cookies and an HttpOnly Strict refresh cookie. Existing validation and ORM parameterization govern input; club media uses the authorization-aware upload and delivery endpoints. React renders text as escaped values. Production error responses and auth rate limits are covered in the identity middleware and tests. These controls require rechecking on the real proxy and operational configuration. [Django deployment checklist](https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/)

Local registration and reset use the file mailbox. Production can now configure an explicit STARTTLS SMTP relay and verified sender without changing local behavior or opening the identity release gate. Delivery and password recovery through real mail remain unverified. The production-mode Django check reported only the domain-dependent HSTS subdomain and preload warnings. Enable either after confirming HTTPS for the domains affected.

## Production configuration and release gates

| Priority | Finding and release condition |
| --- | --- |
| P0 | The production identity gate keeps account services and Django Admin closed. Before opening it, validate privileged MFA, recovery, provider configuration and external mail under an approved release policy. |
| P1 | Choose the approved Vercel project, Django WSGI service, persistent MySQL and canonical HTTPS domain. Verify proxy host and protocol, exact Google origin, CSRF, refresh cookies and remote MySQL TLS. Verify deploy-time static collection and authorization-aware database-backed media. |
| P1 | Rehearse production migrations, backups and restore on a separate target, monitoring and rollback. Previous local restore evidence is recorded in the production audit. |
| P2 | Decide HSTS subdomain and preload policy when the domain inventory is known. Obtain the original academic brief for formal sign-off. |
| P3 | Extend independent browser and hosting-platform coverage after the approved production setup exists. |

Environment checklist: set `SPORTSYNC_DEBUG=0`, `SPORTSYNC_SECRET_KEY`, exact `SPORTSYNC_ALLOWED_HOSTS`, `SPORTSYNC_IDENTITY_APP_ORIGIN`, the `SPORTSYNC_DB_*` connection settings and `SPORTSYNC_GOOGLE_PROD_CLIENT_ID`. Use `SPORTSYNC_CSRF_TRUSTED_ORIGINS` and `SPORTSYNC_TRUST_PROXY_HTTPS` only for the reviewed proxy arrangement. `SPORTSYNC_JWT_SIGNING_KEY` and bounded lifetime settings are optional. Configure `SPORTSYNC_SMTP_HOST`, `SPORTSYNC_SMTP_PORT`, `SPORTSYNC_SMTP_FROM` and optional paired relay credentials. Keep secrets server-side. [Environment template](../.env.example) · [Deployment, restore and rollback checklist](../DEPLOYMENT.md)

Vercel serves the frontend and UI deep links. Route API and liveness requests to the approved Django HTTPS upstream before the placeholder API rule. Keep Django Admin on a restricted administrative origin or network. Use a same-origin browser API path and verify actual proxy forwarding and `Set-Cookie` behavior. Production hosting and durable MySQL costs remain unapproved. [Vercel rewrite documentation](https://vercel.com/docs/routing/rewrites)

## GitHub preparation

The high-signal secret scan reviewed 593 tracked and publishable untracked paths and reported no matches. `.env`, runtime credentials, MySQL data, local mailbox, test logs, screenshots, dumps, virtual environment, `node_modules` and build output belong outside future commits. The largest reviewed file was the licensed 2.75 MB manifesto WebM. This scan is a working-tree check. Review history and staged content before an approved push. [Media register](../MEDIA_REGISTER.md)

Proposed checkpoints are the approved UI and media, the existing Phase 12 workflows, and the Phase 12.1 administration, mail configuration and audit. Before staging, re-run secret and license reviews and inspect intended paths. Before a future push, verify the destination and the Vercel Git deployment policy. The current checkout remains local and unstaged on `main` at `c1d56bc`.

## Validation and changed files

- Django baseline on isolated MySQL completed with 261 passed, zero failed and zero skipped. After the admin changes, the marketplace and admin regression module completed with eight passed, zero failed and zero skipped. [Baseline](../.runtime/phase12-1-django.log) · [Admin regression](../.runtime/phase12-1-admin.log)
- TypeScript and the production frontend build passed. The selected Playwright run covered browser identity, JWT, coaching, responsive and accessibility regressions with 24 passed, zero failed and two fixture-dependent skips. Both skipped tests then passed against a dedicated preview using synthetic staff and coach records in `sportsync4_test`. Combined coverage was 26 distinct passed, zero failed and zero unresolved skips. [Build](../.runtime/phase12-1-build.log) · [Browser suite](../.runtime/phase12-1-browser.log) · [Isolated coaching run](../.runtime/phase12-1-coaching-browser.log)
- npm reported zero production advisories. OSV returned zero matches for the 93 pinned manifest and lockfile entries queried. These results reflect the advisory databases at the time of the checks. [npm results](../.runtime/phase12-1-npm-audit.json) · [OSV results](../.runtime/phase12-1-osv.log)
- Production-mode Django configuration checks ran with synthetic SMTP configuration and the isolated database. They reported two HSTS policy warnings and no errors. [Deploy check](../.runtime/phase12-1-deploy.log)

Implementation files are `.env.example`, `backend/config/settings.py`, `backend/accounts/admin.py`, `backend/accounts/security.py`, `backend/athlete_progress/admin.py` and `backend/catalogue/test_club_marketplace.py`. Documentation files are this report, `ACADEMIC_COMPLIANCE.md`, `DEPLOYMENT.md`, `PRODUCTION_AUDIT.md`, `PROGRESS.md` and `COST_REGISTER.md`.

Final Git checks passed. The short-status listing contains 131 modified entries, one deleted entry and 77 untracked entries, with an empty staging area. This includes the inherited work.
