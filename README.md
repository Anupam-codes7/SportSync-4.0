# SportSync

SportSync is a multi-sport club platform for discovering sports and venues, reserving facilities, managing training and attendance, tracking athlete progress, and running memberships and venue operations.

React, TypeScript and Vite provide the browser application. Django and Django REST Framework expose the API and persist operational records in MySQL 8.4. Password and Google sign-in use server-side sessions and short-lived JWTs. Privileged access requires MFA in production.

| Academic verification | URL |
| --- | --- |
| Public source | Pending publication |
| Live application | Pending verified deployment |
| Deployment health | Pending verified deployment |

The proposed academic topology uses a Vercel frontend and a Render Django upstream with a same-origin API rewrite. Setup and release verification are documented in the [deployment report](docs/PHASE_12_5_8C_FINAL_DEPLOYMENT.md).

See [PLANS.md](PLANS.md) for sequencing, [DESIGN.md](DESIGN.md) for Velocity Blue and the creative plan, [PROGRESS.md](PROGRESS.md) for checkpoint status, and [PRODUCTION_AUDIT.md](PRODUCTION_AUDIT.md) for evidence. [COST_REGISTER.md](COST_REGISTER.md) records costs and production dependencies. [AGENTS.md](AGENTS.md) defines workspace constraints.

## Frontend

Use Node.js 24 and npm. From `frontend/`, run `npm ci`, then `npm run dev -- --port 4174`. Run `npm run build` for the type check, production bundle and pre-rendered homepage.

Use `http://localhost:4174` for authentication development. The dev-only Google lab and [operator setup](docs/IDENTITY_ARCHITECTURE.md#operator-setup) exercise the official popup once the development web client is configured.

See the [Google activation guide](AUTH.md), [authentication architecture](AUTHENTICATION_SETUP.md), [API reference](API_DOCUMENTATION.md), [MySQL setup](DATABASE_SETUP.md), [Django application and schema reference](docs/DJANGO_ARCHITECTURE.md), [deployment gates](DEPLOYMENT.md) and [academic compliance matrix](ACADEMIC_COMPLIANCE.md).

The local system exposes sports at `/sports`, customer and staff dashboards at `/account`, and authorized reporting at `/staff/analytics`. The development-only component lab is at `/lab`. [Academic demonstration and Phase 5 gates](docs/LOCAL_RELEASE.md)

## Local MySQL and Django

The Windows helper uses the installed MySQL 8.4 server binary, binds to `127.0.0.1:33084`, and stores data and private connection settings under the ignored `.runtime/mysql` directory. Set `SPORTSYNC_MYSQLD` if the binary is installed elsewhere.

From the repository root, create a Python 3.15 virtual environment and install `backend/requirements.txt`. Start the isolated server in its own terminal:

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
& ./.venv/Scripts/python.exe tools/local_mysql.py start
```

In a second terminal, migrate the development schema, load the editorial sports, and start the API:

```powershell
& ./.venv/Scripts/python.exe tools/local_mysql.py manage migrate migrate
& ./.venv/Scripts/python.exe tools/local_mysql.py manage runtime import_editorial_sports
& ./.venv/Scripts/python.exe tools/local_mysql.py manage runtime runserver 127.0.0.1:8004
```

For local admin access, use the [verified operator setup](DATABASE_SETUP.md#local-django-admin). Vite proxies `/api` to Django in development and preview. Set `SPORTSYNC_API_TARGET` before starting Vite if using another approved upstream.

Run Django tests with `tools/local_mysql.py manage test test`. This command uses the separately provisioned `sportsync4_test` database. From `frontend/`, run `npm exec playwright test` with Django and Vite running. The browser suite uses Chrome installed on the machine.
## Club marketplace

Start at `/for-clubs` to register a sports club or `/clubs` to discover published facilities. See the [club owner guide](CLUB_OWNER_GUIDE.md) for local onboarding, approval and workspace access.

## Public Source Release

This repository contains the SportSync 4.0 academic application source code.

Selected third-party photographs, video files and derived posters are omitted
from this public repository pending redistribution clearance.

The complete authorized application media is managed separately.
Some visual assets may therefore be unavailable when building this
repository independently.

See MEDIA_REGISTER.md for media attribution and licensing information.
