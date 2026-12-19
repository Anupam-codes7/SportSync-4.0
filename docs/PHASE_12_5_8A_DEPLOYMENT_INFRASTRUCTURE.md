# Phase 12.5.8A · Deployment infrastructure

SportSync has a local, production-mode configuration for the proposed ₹0 academic demo. Render, Vercel and the external MySQL database still need an approved hosted validation. The production identity gate is closed. The approved frontend, local startup and database architecture carry forward from [Phase 12.1](PHASE_12_1_READINESS.md) and [Phase 12.2](PHASE_12_2_SECURITY.md).

## Runtime decision and initial findings

The workstation reported Python 3.15.2, Node 24.22.3 and npm 11.19.1. The private Git remote is configured as `origin`. Remote emptiness and the previous review of eight synthetic Gitleaks findings are owner-provided baseline evidence. The existing React build uses Vite and prerendering. Django serves application data via MySQL, and uses a separate API delivery path for authorized club media.

Use **Python 3.14.10** for the proposed Render build. Render documents this exact version as its current default and supports selecting it through `PYTHON_VERSION`. PyPI metadata for every pinned direct dependency accepts 3.14. Django 6.1.4 needs Python 3.12 or newer, and DRF 3.18.3 and mysqlclient 2.3.2 need 3.10 or newer. PyPI publishes Linux CPython 3.14 artifacts for Pillow and compatible ABI3 artifacts for cryptography. The mysqlclient 2.3.2 Linux x86-64 wheel was not identified. Confirm the source build with `pkg-config` and the MySQL or MariaDB development headers on the actual Render build image. Inspect what native client the resulting extension links to and verify TLS behavior before considering a driver change. The Windows PyMySQL TLS success and mysqlclient error are owner-reported. This phase did not verify a Render build, Linux execution or Enzonic connectivity. Vercel supports Node **24.x**. Its managed patch release may differ from the local one. [Render Python versions](https://render.com/docs/python-version) · [Native build image](https://render.com/docs/native-runtimes) · [mysqlclient installation](https://pypi.org/project/mysqlclient/2.3.2/) · [Vercel Node versions](https://vercel.com/docs/functions/runtimes/node-js/node-js-versions)

The two added pins are Gunicorn `27.0.1` for the Linux WSGI process and WhiteNoise `6.12.0` for Django-owned static files. Both publish platform-independent wheels and require Python 3.10 or newer. Dependency compatibility and package availability do not establish that Gunicorn can run on Windows. [Gunicorn package](https://pypi.org/project/gunicorn/27.0.1/) · [WhiteNoise package](https://pypi.org/project/whitenoise/6.12.0/)

## Render dashboard configuration

Use manual dashboard setup after approval. This single free Web Service can be configured without a Blueprint and keeps deployment and billing selection explicit.

| Setting | Proposed value |
| --- | --- |
| Repository, branch | Existing private GitHub repository, `main` after approval |
| Service, instance | Web Service, Free |
| Runtime and root | Python native, `backend` |
| Runtime pin | `PYTHON_VERSION=3.14.10` |
| Build | `python -m pip install -r requirements.txt && python manage.py collectstatic --noinput` |
| Start | `gunicorn --config gunicorn.conf.py config.wsgi:application` |
| Liveness | `/api/health/` |
| Readiness | `/healthz/` and `/api/health/database/` for explicit integration checks |
| Deploy policy | Auto-Deploy Off. Deploy only after separate approval |

The Gunicorn file binds to Render's `PORT` on all interfaces. It uses one `gthread` worker, two threads, a 45-second worker timeout, 25-second graceful shutdown and five-second keepalive. These are conservative initial settings for the published 512 MB tier. Monitor memory and stalls on the actual service. Gunicorn access logging is disabled, and its operational formatter removes message arguments and exception details. Cloud platform logs remain a separate review surface. Never put secrets in request URLs or emit request bodies or headers in application logs. Render health requests use the Render hostname or a verified custom domain. Confirm a direct HTTPS liveness response during first deployment and treat readiness as a separate MySQL wake-up check. [Render pricing](https://render.com/pricing) · [Render health checks](https://render.com/docs/health-checks) · [Render web services](https://render.com/docs/web-services)

Render Free can spin down, uses ephemeral local storage and has monthly usage limits. Keep the canonical records and relevant club media in MySQL. Confirm HTTPS outbound database connectivity and quotas on hosted smoke tests. Port 3306 is outside Render's documented SMTP block list, which does not demonstrate end-to-end access. Keep cloud migrations and demo seeding out of build and startup. Once approved, run migrations from a separately controlled Linux environment using a dedicated migration principal. Render's Free plan does not provide the paid pre-deploy command. [Render Free limits](https://render.com/docs/free) · [Deployment commands](https://render.com/docs/deploys) · [Outbound ports](https://render.com/docs/outbound-connections)

## Vercel dashboard configuration

Use Hobby for the personal, non-commercial academic demo, subject to provider account eligibility and no card requirement at onboarding. Set root `frontend`, preset Vite, Node `24.x`, install `npm ci`, build `npm run build`, and output `dist`. Keep deployment on hold until explicitly approved. Vercel's build still prerenders the current React application with no public `VITE_*` secret or backend credential. [Vercel Hobby](https://vercel.com/docs/plans/hobby) · [Vercel external rewrites](https://vercel.com/docs/routing/rewrites)

Once assigned, use the real public Render HTTPS hostname for an external API route, after the existing global security headers and before `filesystem`, the API/admin rejection rule and the SPA fallback. The route source is `/api(/.*)?` and the destination template is `https://<actual-render-host>/api$1`. Preserve query strings and verify `/api/v1/clubs/media/` through the same route. Keep the API rejection rule for unmatched API paths and leave `/admin` on the restricted backend entry. Avoid frontend HTML fallbacks or cached responses for private API errors. Preserve upstream status, content type, `Cache-Control`, and every `Set-Cookie` header. Keep the existing CSP, COOP, referrer policy and MIME protections. No placeholder rewrite is active in source control.

On the hosted route, measure the actual upstream `Host`, `Origin`, HTTPS forwarding and cookies without logging values that contain credentials. The backend must receive an allowed hostname and trust forwarded HTTPS only from the reviewed proxy chain. Configure exact CSRF trusted origins if upstream host and browser origin differ. The current production Google selector checks the canonical request host, so a Vercel rewrite that forwards the Render hostname requires a verified canonical-host solution in 12.5.8B. Keep CORS closed and the JWT refresh cookie HttpOnly and first-party. When enabling identity, separately confirm where the same-origin `/api/v1/auth/mfa/` page returns after an admin flow. Avoid granting public Vercel routing to Django Admin just to make that return work.

## Environment and TLS

| Scope | Values |
| --- | --- |
| Django | `SPORTSYNC_DEBUG=0`, strong `SPORTSYNC_SECRET_KEY`, exact `SPORTSYNC_ALLOWED_HOSTS`, `SPORTSYNC_IDENTITY_APP_ORIGIN=https://<actual-vercel-host>` |
| Proxy | `SPORTSYNC_TRUST_PROXY_HTTPS=1` only after confirming provider header handling. Set `SPORTSYNC_CSRF_TRUSTED_ORIGINS` to exact required HTTPS origins |
| Database | `SPORTSYNC_DB_NAME=main`, provisioned DNS hostname, `SPORTSYNC_DB_PORT=3306`, secret runtime user and password, absolute `SPORTSYNC_DB_TLS_CA` |
| Identity (future activation) | Separate Fernet `SPORTSYNC_MFA_ENCRYPTION_KEY`, optional dedicated `SPORTSYNC_JWT_SIGNING_KEY` of at least 32 bytes, exact-host `SPORTSYNC_GOOGLE_PROD_CLIENT_ID` |
| Email (future integration) | Existing SMTP variables remain available for compatible environments. Render Free needs a separately approved server-only HTTPS API key and verified sender settings |
| HSTS | Keep `SPORTSYNC_HSTS_INCLUDE_SUBDOMAINS=0` and `SPORTSYNC_HSTS_PRELOAD=0` pending owner domain review |

Use the provider-published CA bundle if one is supplied. For a chain rooted in a public CA, use the maintained Linux system trust bundle after confirming that chain in the provider's materials, typically `/etc/ssl/certs/ca-certificates.crt` on Debian. For a dedicated CA, use an authenticated provider PEM as a Render secret file and point `SPORTSYNC_DB_TLS_CA` to its absolute path. Do not pin an expiring leaf certificate. Confirm from approved Linux with the configured driver that the known DNS hostname connects, the selected cipher is nonempty, `SELECT 1` works, and the Django readiness endpoint responds. With disposable test credentials and a controlled endpoint, require failure with an unrelated CA and independently with a mismatched hostname. A successful encrypted connection alone does not verify certificate identity. Retain `ssl_mode=VERIFY_IDENTITY`, Django's MySQL engine, `utf8mb4`, strict SQL mode and connection health checks. Keep automated tests on `sportsync4_test`. [Driver TLS options](https://github.com/PyMySQL/mysqlclient/blob/main/doc/user_guide.rst) · [Enzonic external TLS overview](https://enzonic.com/cloud) · [Placeholder template](../.env.example)

## Static delivery and security boundary

Production WhiteNoise runs immediately after Django SecurityMiddleware. `collectstatic` writes ignored `backend/static-collected`; the manifest backend fingerprints and compresses app and admin assets. The native MFA form uses its existing markup. The static server serves collected files only. Club media still uses its publication and authorization checks on the application API. Local Vite and Django startup, admin access controls, MFA, HTTPS redirects, cookie settings and secure database defaults are preserved. The two existing HSTS policy warnings remain expected.

## Email choice for Phase 12.5.8B

Render Free blocks SMTP ports 25, 465 and 587. Prefer an HTTPS transactional adapter for Django's existing proof email backend. Resend is an option for a restricted single-recipient smoke test using its provider test sender, subject to account approval without a card. Arbitrary recipients need an authenticated sending domain. Brevo offers an HTTPS API and a free quota of 300 sends per day, but sender activation and usable domain authentication still need confirmation. Its documentation excludes free mailbox domains from DNS authentication. No provider is approved for general registration or password recovery yet. If an existing authorized sending domain and card-free signup cannot be confirmed, retain the email release gate and use the isolated local mailbox for the academic demonstration. [Render SMTP policy](https://render.com/docs/outbound-connections) · [Resend free plan](https://resend.com/pricing) · [Resend test-domain recipient restriction](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain) · [Brevo quota](https://help.brevo.com/hc/en-us/articles/208580669-FAQs-What-are-the-limits-of-the-Free-plan) · [Brevo domain authentication](https://help.brevo.com/hc/en-us/articles/12163873383186-Authenticate-your-domain-with-Brevo-Brevo-code-DKIM-DMARC)

## Phase 12.5.8B plan and gate inventory

`IDENTITY_LOCAL_ENABLED` currently combines a release gate, loopback-only features and synthetic data policy. The production default stays closed in Phase A. The code inventory below groups the non-test call sites. Tests using `override_settings` should be adjusted only when the corresponding policy is explicitly split.

| Existing call sites | Phase B decision |
| --- | --- |
| `config/settings.py`; `accounts/security.py`, `google_credentials.py` | Separate an explicit fail-closed production feature switch from DEBUG, local DB profiles, local mailbox and loopback Google audience. Test canonical HTTPS, sessions, CSRF protection, JWT issue/rotate/revoke and MFA enforcement/recovery across all privileged paths. |
| `accounts/management/commands/provision_identity.py`; `reservations/management/commands/prune_reservation_requests.py` | Keep local provisioning local. Add an explicit production operator bootstrap procedure and review a narrowly scoped maintenance path without making local tools production defaults. |
| `catalogue/facility_views.py`, `club_views.py`; `reservations/service.py`; `coaching/{schedule_views,enrolment_views}.py` | Separate workflow access from synthetic publication policy. Verify facility discovery, readiness, available slots, booking, club media, coaching schedules, enrollment and attendance with authorized and denied accounts. |
| `memberships/{views,subscription_views,subscription_service,service,pass_service}.py`; `commerce/{tax,payments,service}.py` | Enable only reviewed real published plans and workflows with scoped role checks. Keep synthetic payments, offline demonstration tax and other test-only operations separately gated. |
| `equipment/{views,service}.py`; `sports_events/{urls,service}.py` | Separate demo inventory and event visibility from production permissions. Verify activity scope across venues. |
| `catalogue/management/commands/seed_demo_facilities.py`; `coaching/management/commands/seed_demo_{coaching,training,enrolments,attendance}.py`; `memberships/management/commands/seed_demo_memberships.py`; `equipment/management/commands/{seed_demo_equipment,seed_editorial_club}.py`; `sports_events/management/commands/{seed_demo_events,seed_india_events}.py` | Retain local guards on existing fixtures. Use a separate approved and clearly labeled hosted demo initialization procedure with explicit scope, dry run, repeatability and rollback. |

Phase B order is gateway and hosted TLS validation, then authorized schema setup and approved demo initialization, Google and HTTPS mail integration, protected administrator bootstrap and MFA recovery rehearsal, then full release regression and separate activation approval. Exercise cross-venue isolation, identity rate limits, email registration and password reset, public and private booking/coaching, auth/media route handling, and browser cookie behavior with an isolated provider test schema. Verify actual backup and restore and document rollback before changing release traffic. Provider credentials, deployment domains, native Linux driver verification, public email and approval of the release gate remain open.

## Changed files and expenditure

Created `backend/gunicorn.conf.py` and this report. Updated `backend/requirements.txt`, `backend/config/settings.py`, `.gitignore`, and the deployment, progress and cost documentation. The existing environment template already covers current runtime settings. Build and scan evidence is ignored under `.runtime`. Additional expenditure was **₹0**. No infrastructure was created or deployed. No hosted database connection or migration was attempted.

## Validation and Git checkpoint

| Command or check | Exit | Observed result |
| --- | ---: | --- |
| `python -m pip check` | 0 | No broken requirements after installing both pins into `.venv` |
| `tools/local_mysql.py verify` | 0 | Isolated runtime, migration and test profiles on MySQL 8.4.9 at loopback port 33084 |
| `tools/local_mysql.py manage runtime check` | 0 | No issues |
| `tools/local_mysql.py manage runtime makemigrations --check --dry-run` | 0 | No model/migration drift |
| `tools/local_mysql.py manage test test config accounts.test_mfa accounts.test_api_tokens --keepdb --noinput` | 0 | 14 passed, zero failed, zero skipped on isolated test database |
| `python manage.py check --deploy` | 0 | Production-mode settings using a read-only local runtime profile. Two expected HSTS warnings and zero errors. The first run with an intentionally unreachable synthetic database hostname exited 1 because Django's checks queried the database |
| `python manage.py collectstatic --noinput` | 0 | 157 static files collected and 453 post-processed |
| `.runtime/phase12-5-8a-production.py` final smoke | 0 | WSGI import, compressed manifest Admin CSS/JS/SVG, gate response, HTTP redirect, private static 404, no-DB liveness, simulated readiness failure and Gunicorn log sanitization checked. Gunicorn did not bind a listener on Windows |
| `npm run build` | 0 | TypeScript and the Vite production build with prerendering passed |
| `npx playwright test auth.spec.ts theme.spec.ts phase-11-4-home.spec.ts --reporter=line` | 0 | 13 passed, zero failed, zero skipped on the existing local preview |
| Gitleaks `dir <phase-file-snapshot> --redact=100 --no-banner` | 0 | No matches in this phase’s changed and new files, using the checksum-verified v8.30.1 release. No rules or history changed |
| `git diff --check` and `git diff --cached --check` | 0 each | Clean whitespace checks and empty staging area |

The checkout remains local on `main` at `c1d56bc`. Short status includes 131 modified entries, one deleted entry and 85 untracked entries. These counts include inherited work. Phase 12.5.8B requires explicit approval.

[PyPI metadata](../.runtime/phase12-5-8a-pypi.log) · [Backend tests](../.runtime/phase12-5-8a-django.log) · [Production smoke](../.runtime/phase12-5-8a-production.log) · [Build](../.runtime/phase12-5-8a-build.log) · [Playwright](../.runtime/phase12-5-8a-playwright.log) · [Gitleaks](../.runtime/phase12-5-8a-gitleaks.log)
