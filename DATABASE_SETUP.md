# SportSync MySQL setup

## Local Django Admin

From the repository root, verify the isolated profiles before running any Django database commands. Use the existing virtual environment.

```powershell
. .\.venv\Scripts\Activate.ps1
python tools/local_mysql.py verify
python tools/local_mysql.py manage runtime check
python tools/local_mysql.py manage runtime showmigrations --plan
python tools/local_mysql.py manage migrate migrate --plan
# Run the next command only when the reviewed plan requires changes and the backup is verified.
python tools/local_mysql.py manage migrate migrate
$operatorEmail = Read-Host "Verified local operator email"
python tools/local_mysql.py manage runtime provision_identity create-superadmin --email $operatorEmail --confirm-identity
python tools/local_mysql.py manage runtime runserver 127.0.0.1:8004
```

Open `http://127.0.0.1:8004/admin/`. The project’s provisioning command prompts for the password, records operator-confirmed identity, creates the Django superuser and writes an audit entry. Standard `createsuperuser` sets Django’s staff and superuser flags. The SportSync business admin requires verified operator identity. Club owner and venue staff role grants do not confer that authority.

## Backup and restore rehearsal

Phase 12 used [the workspace backup script](.runtime/phase12/backup.py) to run MySQL 8.4 `mysqldump` against verified `sportsync4_dev` with `--single-transaction --quick --no-tablespaces --set-gtid-purged=OFF --skip-add-drop-table --skip-triggers --default-character-set=utf8mb4`. The migration profile supplied credentials to the child process. The script writes a new file only and verifies its completion marker and SHA-256. It includes sensitive development data. Store it under private access and keep it outside Git. The application schema has no trigger migrations. Before using this method on another environment, inventory its routines, events and triggers and extend the backup if required.

Run `python .runtime/phase12/backup.py` from the root only into a fresh private evidence location. Run `python .runtime/phase12/restore.py` with a fresh destination directory. The rehearsal initializes a separate workspace MySQL instance with networking disabled, uses Windows shared memory, sets an ephemeral password and imports into `sportsync4_restore`. Both scripts refuse the existing dump/datadir as output. The restore checks the dump fingerprint and compares every table’s DDL and row count, migration state and two representative join counts with the source. Keep the source idle for an exact comparison. The rehearsal stopped the temporary instance at completion. Never restore over the active schema. For a release, repeat this procedure on the approved hosting architecture and retain a dated, encrypted backup and controlled restoration instructions.

See the [Django architecture, table inventory and ER diagrams](docs/DJANGO_ARCHITECTURE.md). The local migration plan was empty during Phase 12.

The repository already has an isolated MySQL 8.4 runtime. Use the existing helper from the repository root. It verifies the runtime and migration users on `sportsync4_dev` and the test user on `sportsync4_test`, all on loopback port 33084. The previous MySQL service and `sports_club` schema are outside this workflow.

```powershell
.venv/Scripts/python.exe tools/local_mysql.py verify
.venv/Scripts/python.exe tools/local_mysql.py manage runtime showmigrations accounts
.venv/Scripts/python.exe tools/local_mysql.py manage migrate migrate --plan
.venv/Scripts/python.exe tools/local_mysql.py manage test test
```

For an independently provisioned server, have the database owner provision a UTF-8 MySQL database and separate migration and runtime users. Set `SPORTSYNC_DB_HOST`, `SPORTSYNC_DB_PORT`, `SPORTSYNC_DB_NAME`, `SPORTSYNC_DB_USER` and `SPORTSYNC_DB_PASSWORD`. Remote production MySQL requires network and TLS controls for the chosen infrastructure. Django uses `django.db.backends.mysql` and mysqlclient with `utf8mb4`, strict SQL mode and connection health checks. [Django MySQL notes](https://docs.djangoproject.com/en/6.0/ref/databases/#mysql-notes)

| Table | Purpose |
| --- | --- |
| `accounts_user` | Canonical account and profile, unique email and credential state |
| `accounts_externalidentity` | User FK, unique Google provider/subject and unique user/provider |
| `accounts_venueroleassignment` | Venue role, active scope and grant/revocation history |
| `accounts_emailproof`, `accounts_googlechallenge`, `accounts_authratebucket` | Hashed proofs, one-time provider challenges and throttling |
| `django_session` | Existing browser sessions |
| `accounts_apigrant` | Additive grant with a user FK, unique hashed session binding, credential-state fingerprint, current refresh identifier fingerprint and indexed expiration |

Migration `accounts.0004_api_grant` creates the last table. It leaves existing columns and records intact. Before a release, record the migration plan and make and restore-test a protected backup on an approved isolated target. A code rollback can leave the unused additive table in place. Reversing the migration explicitly removes the grant table, invalidates JWTs and requires separate approval for any populated environment. Existing session records and other tables remain independent.

Use `GET /api/health/` for app liveness and `GET /api/health/database/` or `GET /healthz/` for readiness. Readiness returns 503 on database failure with no connection details. No professor-supplied external schema was available for comparison.
## Phase 11 marketplace migration

`catalogue.0003_club_marketplace` adds nullable marketplace ownership, locality, city and public details to `Venue`, plus the playing environment on `Facility`. It creates application, action history and image tables. Unique application and image references, a one-to-one venue link, a status-to-venue check and unique image slots constrain the new records. Approval uses the existing venue role, facility, operating-period and sport relationships.

The migration has no data backfill. Legacy venues, roles and bookings keep their current relationships. It was applied only to the isolated local `sportsync4_dev` schema. Verify with `.venv/Scripts/python.exe tools/local_mysql.py manage runtime showmigrations catalogue`. For an application rollback, retain the additive tables and take a backup before any later schema reversal. Reversing the migration after use would remove Phase 11 data.
