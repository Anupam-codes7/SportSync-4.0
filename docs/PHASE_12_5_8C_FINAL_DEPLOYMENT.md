# Phase 12.5.8C academic deployment preparation

## Local preview

Vite was listening on 4174 and isolated MySQL 8.4.9 was listening on 33084. Vite returned HTTP 502 because its configured Django upstream, 127.0.0.1:8004, had no listener. Restarted it with `powershell -NoProfile -File tools/start_identity.ps1` after verifying all three isolated database profiles. The existing preview then returned HTTP 200 for API health, MySQL readiness, clubs, coaches and membership plans. No application code change was needed.

| Focused check | Result |
| --- | --- |
| Chrome re-run of B.2 failures | 3 passed, 0 failed, 0 skipped. Signed-out booking intent, live coaching directory/profile and live MySQL memberships. Booking used fixture authentication and availability responses. |
| Club management smoke through Vite | Sign-in redirect preserved the owner return path and the live owner API returned 403 anonymously. |
| `.venv/Scripts/python.exe tools/local_mysql.py manage test test catalogue.test_club_marketplace config.test_workflow_policy` | Exit 0. 13 passed, 0 failed, 0 skipped, including authenticated ownership and scope on isolated MySQL. |

The Chrome re-run used `npx --no-install playwright test reservations.spec.ts coaching.spec.ts memberships.spec.ts --grep 'signed-out booking keeps|live directory filters|local MySQL plans' --reporter=line`. Authenticated owner browser management was covered at the Django API layer in this phase.

## Publication verdict

**Hold publication of the complete Git history.** Redacted Gitleaks scans of all reachable history and the publishable working tree each returned exit 1 with the same eight B.2 findings. Their exact historical locations matched B.2. All eight values are synthetic account, refund, reservation or API-example fixtures, with no matches outside their fixture files in the publishable source scan. The current and historical path checks found no environment files beyond the placeholder template, SQL dumps, database files, runtime directories or private key files. This is evidence from targeted checks, with no findings suppressed.

- Review the publication rights for Pexels-derived `frontend/public/media/editorial/`, the `landing/manifesto.*` edits and the `velocity/` sport films, including historical versions. Pexels permits in-app use and restricts redistribution through stock platforms. Its public summary does not independently clear each asset’s raw source-repository distribution. Carry Wikimedia attribution, modification statements and applicable share-alike terms for the cricket and basketball derivatives. [Pexels license](https://www.pexels.com/license/) · [B.2 asset inventory](PHASE_12_5_8B_2_MEDIA_INVENTORY.md) · [Media register](../MEDIA_REGISTER.md)
- Inter, Barlow Condensed and IBM Plex Mono have notices under `frontend/public/licenses/`. React Bits has source and bundled notices. Preserve these in public artifacts. Keep the third-party register with the release and confirm the terms for publishing adapted React Bits source in the application repository. Review `docs/redesign/phase-00/01_PROJECT_INTELLIGENCE.md` before inclusion because it contains workstation-specific notes. [React Bits maintainer guidance](https://github.com/DavidHDev/react-bits/discussions/1101)
- Shortest compliant path after approval is a separate, reviewed source snapshot with no inherited Git objects, retaining license notices and excluding uncleared binaries and internal notes. Document that omitted deployment artwork is supplied from the privately managed, authorized application source. If the professor requires public history or a self-contained public build, clear the binaries first or obtain approval for substitutions.

## Hosting configuration

| | Exact settings after authorization |
| --- | --- |
| Render Free | Native Python web service, root `backend`, `PYTHON_VERSION=3.14.10`. Build `python -m pip install -r requirements.txt && python manage.py collectstatic --noinput`. Start `gunicorn -c gunicorn.conf.py config.wsgi:application`. Health check `/healthz/`. Leave pre-deploy blank. |
| Vercel Hobby | Vite preset, root `frontend`, Node 24.x, install `npm ci`, build `npm run build`, output `dist`. Keep the existing security headers and SPA fallback. After hosts are assigned, insert the following two entries before the existing API/Admin/health rejection in `frontend/vercel.json`. |

```json
{ "src": "/api/(.*)", "dest": "https://ACTUAL_RENDER_HOST/api/$1" },
{ "src": "/healthz/?", "dest": "https://ACTUAL_RENDER_HOST/healthz/" }
```

Required values are `SPORTSYNC_DEBUG=0`, `SPORTSYNC_SECRET_KEY`, `SPORTSYNC_ALLOWED_HOSTS=ACTUAL_RENDER_HOST`, `SPORTSYNC_PRODUCTION_API_HOST=ACTUAL_RENDER_HOST`, and both `SPORTSYNC_IDENTITY_APP_ORIGIN` and `SPORTSYNC_CSRF_TRUSTED_ORIGINS` set to the same exact HTTPS Vercel origin. Supply `SPORTSYNC_DB_HOST`, `SPORTSYNC_DB_PORT`, `SPORTSYNC_DB_NAME`, `SPORTSYNC_DB_USER`, `SPORTSYNC_DB_PASSWORD`, and an absolute `SPORTSYNC_DB_TLS_CA`. Supply `SPORTSYNC_MFA_ENCRYPTION_KEY` before approved identity activation. Optional keys are `SPORTSYNC_GOOGLE_PROD_CLIENT_ID` and `SPORTSYNC_JWT_SIGNING_KEY`. Leave `SPORTSYNC_LOCAL_DB_PROFILE`, `SPORTSYNC_PRODUCTION_ADMIN_HOST`, and `SPORTSYNC_SMTP_*` unset. Keep identity, workflows and demo switches at 0 on the hosted service until validation. Hosted email registration, password recovery, Admin and financial writes stay closed under existing policy.

**Ingress and TLS remain blockers.** Confirm exclusive socket-peer CIDRs and provider overwriting of the single HTTPS forwarding header before setting `SPORTSYNC_TRUSTED_HTTPS_PROXY_NETWORKS`. Keep the legacy trust flag off. Prove real native Linux mysqlclient build and Enzonic certificate and hostname validation, provider permissions and restore access. Render Free has no interactive shell or paid pre-deploy hook. [Render Free](https://render.com/docs/free) · [Python pin](https://render.com/docs/python-version) · [Vercel Hobby](https://vercel.com/docs/plans/hobby) · [Enzonic public documentation](https://enzonic.com/cloud)

## Manual MySQL runbook

After approval, use an existing operator-controlled Linux workstation or WSL instance with Python 3.14.10, native client development headers and MySQL 8.4 client tools. Use a schema-scoped migration principal and a separate runtime DML principal. Keep passwords in private environment or interactive prompts. The following assumes exported exact target names, `RESTORE_SCHEMA` and `RESTORE_USER` identify a separate approved restore target, `BACKUP_USER` is approved for backup, and `BACKUP_FILE` is on encrypted private storage.

```bash
set -euo pipefail
umask 077
cd backend
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -c 'import MySQLdb; print(MySQLdb.get_client_info())'
tls=(--ssl-mode=VERIFY_IDENTITY --ssl-ca="$SPORTSYNC_DB_TLS_CA" --host="$SPORTSYNC_DB_HOST" --port="$SPORTSYNC_DB_PORT")
mysql "${tls[@]}" --user="$SPORTSYNC_DB_USER" --password "$SPORTSYNC_DB_NAME" -e "SELECT DATABASE(), VERSION(); SHOW SESSION STATUS LIKE 'Ssl_cipher';"
mysqldump "${tls[@]}" --user="$BACKUP_USER" --password --single-transaction --no-tablespaces --set-gtid-purged=OFF "$SPORTSYNC_DB_NAME" > "$BACKUP_FILE"
mysql "${tls[@]}" --user="$RESTORE_USER" --password "$RESTORE_SCHEMA" < "$BACKUP_FILE"
python manage.py check --deploy
python manage.py migrate --plan
python manage.py migrate --noinput
python manage.py migrate --check
export SPORTSYNC_PRODUCTION_IDENTITY=1 SPORTSYNC_PRODUCTION_WORKFLOWS=1 SPORTSYNC_PRODUCTION_DEMO_DATA=1
python manage.py initialize_hosted_demo --expected-host "$SPORTSYNC_DB_HOST" --expected-schema "$SPORTSYNC_DB_NAME" --confirm-academic-demo --dry-run
python manage.py initialize_hosted_demo --expected-host "$SPORTSYNC_DB_HOST" --expected-schema "$SPORTSYNC_DB_NAME" --confirm-academic-demo --apply
```

Before migration, pause writes, verify the backup command succeeded and compare the restored schema, Django migration state and representative counts. Test a valid unrelated CA and a reachable hostname absent from the server certificate separately and require certificate verification failure. Confirm the same TLS checks using Django on the native driver. Stop if any check fails. Use the three activation variables only in the operator shell for initialization until hosted activation is approved. Review the dry run before applying, then revoke migration privileges. Roll back by stopping writes and switching compatible code to the verified restored schema.

Before publishing URLs, confirm upstream Host, canonical Origin, secure cookies, CSRF rejection, MFA, shared-proxy rate limits and private-response caching with real browsers. Verify readiness after Render wakes and the demo booking flow through Vercel. Record the assigned URLs in the README only after smoke tests pass. No cloud database access, commit, push or deployment occurred. Cost was ₹0.
