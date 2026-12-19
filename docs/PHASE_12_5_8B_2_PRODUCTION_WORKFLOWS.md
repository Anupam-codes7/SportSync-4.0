# Phase 12.5.8B.2 production workflows

## Executive summary and policy

Production workflows and hosted demonstration visibility are separate, default-off switches. Workflows require B.1 production identity with its ingress, CSRF and MFA policy. The demo switch requires workflow activation. Public discovery for published records remains available. The hosted switches preserve local-only identity, fixture commands, simulated payments, demonstration tax and mail. Hosted financial writes and email proofs remain closed.

| New setting | Default | Effect when enabled |
| --- | --- | --- |
| SPORTSYNC_PRODUCTION_WORKFLOWS | 0 | Opens eligible existing private workflow routes. Role, ownership and venue checks apply. |
| SPORTSYNC_PRODUCTION_DEMO_DATA | 0 | Allows synthetic records through publication filters. Requires enabled workflows. |

The [162-route endpoint matrix](PHASE_12_5_8B_2_ENDPOINTS.md) describes public, authenticated, role, venue, local and production-disabled operations. Private club media requires a verified applicant or authorized reviewer and retains private no-store headers. Venue role scope excludes synthetic venues when demo visibility is closed. Existing sessions and bearer credentials retain MFA and revocation checks. Customer records remain owner-scoped.

| Area | Prepared hosted workflow |
| --- | --- |
| Sports, clubs and facilities | Catalogue, club publication and discovery, verified owner applications, facility listings and availability, and authorization-aware media. |
| Reservations | Free booking, overlapping allocation prevention, idempotency, cancellation and history. Assigned staff retain scoped operations. |
| Coaching and progress | Public coach/programme discovery and schedules, enrolment, scoped attendance, and owner-only athlete progress and achievements. |
| Memberships | Published plans, subscriptions and expiry, Athlete Pass issue, rotation and venue-scoped verification. Paid activation remains closed. |
| Commerce | Scoped reads of orders, receipts, demonstration invoice snapshots, refund records, adjustments and reconciliation. Hosted financial writes remain closed. |
| Equipment and events | Published inventory, availability and events, athlete commitments and registration, and venue-scoped operations. |
| Dashboards and reporting | Athlete, owner, coach, reception and venue workspaces retain existing role and venue access. Analytics and CSV exports stay scoped. |

## Transactional email

Brevo advertises a card-free plan with 300 email sends per day and an HTTPS transactional API using a server-side API key. Brevo documents individual sender verification by mailbox code when the domain is unauthenticated. Free mailbox domains cannot be DNS-authenticated. Account acceptance, actual sender behavior and arbitrary-recipient delivery for this academic project are unverified. [Brevo free plan](https://help.brevo.com/hc/en-us/articles/208589409-About-Brevo-s-pricing-plans) · [Sender verification](https://help.brevo.com/hc/en-us/articles/208836149-Create-a-new-sender-From-name-and-From-email) · [Domain authentication](https://help.brevo.com/hc/en-us/articles/12163873383186-Authenticate-your-domain-with-Brevo-Brevo-code-DKIM-DMARC) · [Transactional API](https://developers.brevo.com/reference/send-transac-email)

Resend advertises a card-free tier with 3,000 messages per month and 100 per day. The HTTPS API uses a server-side bearer key. The shared test sender delivers only to the account's own email address. Arbitrary recipients require a verified sender domain. Account acceptance and delivery are unverified. [Resend free plan](https://resend.com/pricing) · [Card-free eligibility](https://resend.com/products/transactional-emails) · [Test sender restriction](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain) · [Send API](https://resend.com/docs/api-reference/emails/send-email)

Render Free blocks standard outbound SMTP ports 25, 465 and 587. An approved card-free sender domain and real delivery are unresolved. The HTTPS adapter and its mocked integration tests are deferred. Existing SMTP settings remain available. Hosted password registration, reset, third-party mailbox proofs and password addition remain closed. The restricted academic flow can use authorized password accounts or GIS subject to existing authoritative mailbox proof rules. [Render outbound limits](https://render.com/docs/outbound-connections)

## Hosted demo initialization

Use a dedicated demo schema with runtime writes paused. The command requires both production switches and explicit operator confirmation. It validates the configured DNS host, connected schema, MySQL 8.4 server, verified TLS mode and negotiated cipher. A single transaction includes the editorial sports, labelled club, facilities, coaches, programmes, schedules, memberships, equipment and event. Stable references prevent duplicate rows. The synthetic club owner is disabled, and fixture coaches have unusable passwords. The initializer does not provision public login passwords, platform administrators, payment records or pretend operational transactions.

```sh
python manage.py initialize_hosted_demo --expected-host APPROVED_DB_HOST --expected-schema APPROVED_SCHEMA --confirm-academic-demo --dry-run
python manage.py initialize_hosted_demo --expected-host APPROVED_DB_HOST --expected-schema APPROVED_SCHEMA --confirm-academic-demo --apply
```

Review the dry run before applying. It rolls back rows, while MySQL may still advance auto-increment counters. Re-runs preserve existing fixture dates. Review date-sensitive sessions and events before a live demo. Use verified pilot accounts for interactive athlete exercises. Hosted owner approval and authorized staff exercises require separately provisioned accounts and approved role grants. Rehearse these locally while hosted operator access remains pending. To retire the demo, close its visibility gate and pilot access. Retain the isolated schema until an operator authorizes retirement or switches to the verified pre-demo backup.

## Administrator and ingress

Render supplies a unique onrender.com HTTPS hostname. Vercel Hobby supports an external rewrite and a public production hostname. Hobby Standard Protection covers previews and generated deployment URLs according to its documented scope. A separate hostname alone does not establish restricted Admin access. The free topology has no verified restricted Admin ingress. Leave SPORTSYNC_PRODUCTION_ADMIN_HOST unset. Run backups, migrations and initialization from a controlled operator workstation. The B.1 bootstrap, MFA enrollment and recovery procedure remains subject to restricted ingress validation. [Render web services](https://render.com/docs/web-services) · [Vercel protection](https://vercel.com/docs/deployment-protection) · [B.1 operator procedure](PHASE_12_5_8B_1_PRODUCTION_AUTH.md)

Verify upstream Host, the canonical browser Origin, actual socket peer identity and ingress overwriting of X-Forwarded-Proto. Provider outbound IP or a client header does not establish trusted peer identity. Leave production identity closed until trusted ingress provenance is demonstrated. In the restricted smoke environment verify CSRF, Secure HttpOnly cookies, JWT refresh and revocation, MFA redirects, private no-store behavior from multiple clients, and shared-proxy throttling. Scope the rewrite to API and health routes and preserve the Admin route rejection. [External rewrites](https://vercel.com/docs/routing/rewrites) · [Vercel proxy caching](https://vercel.com/changelog/proxied-responses-now-cacheable-via-cdn-cache-control-headers)

## Cloud MySQL migration

1. Use an approved operator-controlled Linux workstation or existing isolated Linux environment with the same Python and native client as the intended Render build. Confirm Python headers, pkg-config, build tools and client development headers, then install backend/requirements.txt. Check the linked client with `python -c 'import MySQLdb; print(MySQLdb.get_client_info())'`. Render Free lacks shell access and paid pre-deploy commands. The operator machine can run the migration manually when authorized and network access is verified. [mysqlclient build instructions](https://github.com/PyMySQL/mysqlclient) · [Render Free](https://render.com/docs/free) · [Render deployment](https://render.com/docs/deploys)
2. Obtain the exact agreed database DNS name, port, and authenticated CA chain. Configure an absolute CA path and VERIFY_IDENTITY. Use a disposable least-privilege profile to confirm database name, server version, vendor and a nonempty Ssl_cipher. Separately require TLS failure with an unrelated valid CA and with a reachable alias absent from the certificate’s SANs. A network or DNS error cannot prove hostname verification. [mysqlclient TLS options](https://github.com/PyMySQL/mysqlclient/blob/main/doc/user_guide.rst) · [Enzonic public documentation](https://enzonic.com/cloud)
3. Review CREATE, ALTER, INDEX, REFERENCES, DROP and needed DML privileges for a schema-scoped migration account. Scope runtime to SELECT, INSERT, UPDATE and DELETE on the target application schema. Verify separate principals, no global privileges and no runtime DDL. Check actual provider scoping and backup capabilities with the operator.
4. Pause writes and take an encrypted protected backup. For an approved logical backup use a compatible MySQL client and `mysqldump --ssl-mode=VERIFY_IDENTITY --ssl-ca=CA_FILE --single-transaction --no-tablespaces --set-gtid-purged=OFF --host=DB_HOST --port=DB_PORT --user=BACKUP_USER --password DB_SCHEMA` with output redirected to private storage. Restore to a separate approved schema with verified TLS. Compare migration state, schema, representative counts and integrity before proceeding.
5. With the migration profile run `python manage.py check --deploy`, `python manage.py showmigrations --plan` and `python manage.py migrate --plan`. Confirm target and review changes. After explicit cloud authorization apply `python manage.py migrate --noinput` and verify with `python manage.py migrate --check`. Revoke temporary privileges, then initialize demo data only after its own approved dry run. Gunicorn startup remains migration- and seed-free.
6. Use the scoped runtime account and validate readiness. For a failure, pause writes and return to the compatible application and verified restored schema. MySQL DDL is generally nontransactional. Use reverse migrations only when reviewed and rehearsed as reversible.

## Public repository audit

Redacted scans returned the same eight historical locations as B.1. The current matches are a password fixture in backend/accounts/tests.py, three synthetic refund references, three reservation idempotency values, and an API sample value. The matched strings occur only in their respective fixture files in the publishable tree. Pattern results do not certify absence of personal information. Runtime mail, MySQL files, environments, generated builds and verification artifacts remain ignored. Review private operational documents and any personal data prior to publication. The README documents project features, stack, local setup and pending deployment URLs.

A pattern review of 56 publishable text documents found no non-placeholder email addresses and flagged two workstation-path documents. AUTH.md now uses repository-relative setup paths. Review the inherited redesign notes for public suitability separately from the application setup.

The media inventory covers 149 publishable paths and 173 reachable media objects across 149 historical paths. Pexels-derived imagery under frontend/public/media/editorial and credited cinematic films need asset-by-asset verification for standalone redistribution in Git. Obtain written permission, keep those binaries and affected history outside the public release under an approved packaging plan, or seek approval for equivalent generated or redistribution-cleared replacements. Preserve Wikimedia attribution, modification disclosures and applicable derivative share-alike terms, including the cricket and basketball spotlight variants. Reconcile unmatched register filenames and generated provenance before publication. React Bits adapted components carry the bundled MIT plus Commons Clause notice. The maintainer confirms that built application distribution is allowed. Confirm coverage for the planned source release. Inter and Barlow Condensed use SIL OFL 1.1 notices now shipped with the frontend. [Media inventory](PHASE_12_5_8B_2_MEDIA_INVENTORY.md) · [Media register](../MEDIA_REGISTER.md) · [Pexels license](https://www.pexels.com/license/) · [React Bits maintainer guidance](https://github.com/DavidHDev/react-bits/discussions/1101) · [Bundled license](../frontend/src/pages/home/react-bits/LICENSE.md) · [OFL guidance](https://openfontlicense.org/ofl-faq/)

## Files and expenditure

Created backend/config/workflow_policy.py, backend/config/test_workflow_policy.py, backend/catalogue/management/commands/initialize_hosted_demo.py, the endpoint matrix, media inventory, frontend/public/third-party-notices.txt and this report. Updated .env.example, backend/config/settings.py, backend/accounts/security.py, and public visibility call sites in catalogue/facility_views.py, catalogue/club_views.py, coaching/records.py, coaching/schedule_views.py, coaching/enrolment_views.py, equipment/views.py, equipment/service.py, sports_events/urls.py, sports_events/service.py, reservations/service.py, memberships/views.py, memberships/pass_service.py and memberships/subscription_views.py. Extracted fixture entry points in seed_demo_facilities, seed_demo_coaching, seed_demo_training and seed_demo_memberships while retaining the local command guards. Updated verified operator fixtures in catalogue/tests.py, catalogue/test_facilities.py, reservations/tests.py and reservations/test_concurrency.py, plus the README, deployment guide and checkpoint registers. No dependency or schema changes. Additional expenditure was **₹0**. [Cost register](../COST_REGISTER.md)

## Next approved phase

1. Resolve media and documentation publication gaps, complete final regressions, and publish the reviewed repository after approval.
2. Validate the Linux MySQL TLS matrix, backup and restore. Execute the migration and demo command from the approved workstation.
3. Configure Render with root directory `backend`, build command `pip install -r requirements.txt && python manage.py collectstatic --noinput`, start command `gunicorn -c gunicorn.conf.py config.wsgi:application`, and readiness path `/healthz/`. Supply only the runtime database profile and verified CA file to the service. Keep release switches closed until the checks below.
4. Configure Vercel with root directory `frontend`, Node.js 24, install command `npm ci`, build command `npm run build` and output directory `dist`. Use the approved generated frontend hostname as the canonical origin, and add the scoped rewrite to the verified Render upstream. Keep the Admin rejection.
5. Verify ingress provenance before activating identity in the restricted verification stage. Test real GIS, cookies, MFA, throttling, venue isolation, reservation conflicts and CDN behavior. Enable workflows and academic demo visibility only after validation, then record the actual live URLs for certificate verification. Keep hosted Admin and external email closed pending approval and verification.

## Requirement disposition

| Requirement | Disposition |
| --- | --- |
| Default-closed workflow, identity and demo gates and endpoint matrix | Implemented and locally verified. |
| Existing business workflow routes and financial restrictions | Implemented. Django regressions cover the existing services. Hosted verification remains blocked on ingress validation. |
| HTTPS email | Provider capability externally documented. Adapter, sender activation, external delivery and mocked adapter tests deferred pending approved sender configuration. |
| Demo initialization | Implemented. Local dry-run, repeatability and rejection tests use the isolated MySQL test schema. Hosted TLS verification and pilot credential assignment remain deferred. |
| Free Admin ingress | Provider plan limits externally documented. Restricted ingress and hosted role rehearsal remain blocked. |
| Migration and restore | Procedure prepared. Linux native driver compatibility, Enzonic TLS and restore rehearsal remain deferred to authorized deployment. |
| Public repository | Secret candidate provenance review and current/historical media inventory completed locally. Release remains blocked on redistribution and privacy review. |
| Spending | ₹0. |

## Verification results

| Command | Exit | Result |
| --- | ---: | --- |
| `.venv/Scripts/python.exe tools/local_mysql.py verify` | 0 | Verified MySQL 8.4.9 on the isolated loopback listener and the separate runtime, migration and test profiles. |
| `.venv/Scripts/python.exe tools/local_mysql.py manage test test config accounts catalogue reservations coaching memberships commerce equipment sports_events athlete_progress reporting` | 0 | 279 passed, 0 failed, 0 skipped on the test schema. Includes 20-request booking contention, idempotency, role isolation, coaching and attendance, subscriptions and passes, commerce records, equipment/events, dashboards, JWT and MFA. |
| `.venv/Scripts/python.exe tools/local_mysql.py manage test test config.test_workflow_policy` | 0 | Five passed, 0 failed, 0 skipped on the final workflow test file. The last test additionally verifies MFA and cross-venue dashboard denial. Demo dry run and repeatability use the real local database with the remote TLS validator mocked for success. Wrong-target denial uses the actual validator. |
| `python manage.py check`, `python manage.py check --deploy`, `python manage.py makemigrations --check --dry-run` | 0 each | Production switches exercised using isolated MySQL test credentials. Two expected W005/W021 staged HSTS warnings in the deployment check. No migration changes detected. |
| `.venv/Scripts/python.exe -m pip check` | 0 | No broken Python dependency requirements. |
| `npm run build` | 0 | TypeScript validation, Vite client/SSR builds and prerender passed. Third-party notices present in the final production bundle. |
| `npx --no-install playwright test auth.spec.ts jwt.spec.ts --reporter=line --output=../.runtime/browser-tests-b2-auth` | 0 | Six passed, 0 failed, 0 skipped in Chrome. Auth and GIS exchanges use fixture routes. |
| `npx --no-install playwright test auth.spec.ts jwt.spec.ts reservations.spec.ts coaching.spec.ts memberships.spec.ts equipment.spec.ts events.spec.ts dashboard.spec.ts --reporter=line` | 1 | 10 passed, 21 failed, 7 skipped. The preview API health request returned HTTP 502 and the live browser accounts and seeded API were unavailable. Some UI expectations failed after catalogue or facility data failed to load. The hosted browser workflows remain unverified. |
| Redacted Gitleaks v8.30.1 `git .`, `dir <publishable snapshot>`, `git . --staged`, each with `--redact=100 --no-banner` | 1, 1, 0 | Eight synthetic fixture candidates in history and eight in the tree. The staging area was empty. |
| `git diff --check` and `git diff --cached --check` | 0 each | No whitespace errors. |

The first broad Django run reported 18 failure entries across five administrator test cases, including booking-race subtests. Those tests used superuser fixtures without verified email and received the existing Admin denial. Updated only the fixtures and reran. An intervening targeted run had 41 passes and one failure in the new production booking test because the mocked shared clock expired its session. Isolated the reservation service clock and reran successfully.
