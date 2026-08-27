# Rexy Backend (MVP-1)

REST API for the Social Media Autopilot SaaS described in
`Backend_Social_Media_Autopilot_SaaS_v2.md`. This build covers **MVP-1**:
auth, organizations/RBAC, clients, brand profiles, content generation (mock
AI provider) with the §10b safety layer, calendar, media library metadata,
and real Postgres Row-Level Security tenant isolation. Meta/WordPress/Stripe
are modeled with real schemas and service interfaces but stubbed behind
`NotImplementedError`/`501` until real credentials are wired in (see
"What's stubbed" below).

## Stack

FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL 15+ with RLS, JWT auth
(Argon2 password hashing), Pydantic v2.

## Database

Runs against **Neon Postgres** (project `rexy`, id `falling-cloud-20070600`,
branch `production`) — credentials are in `.env` (`POSTGRES_HOST` etc.,
plus `POSTGRES_SSLMODE=require`, which Neon requires and local Postgres
doesn't). The original local Postgres credentials are kept commented out in
`.env` for quick rollback (`POSTGRES_SSLMODE=disable` in that case).

Note for future Neon migrations: **Postgres roles are cluster-wide, not
per-database.** A plain single-database import/restore (which is how this
project's local data ended up on Neon) does not carry over roles like
`rexy_app` or their grants — recreate them manually if you ever re-import
into a fresh Neon branch/project (see `alembic/versions/dbf75d8ad92d_*`,
whose role-creation statements now run in an `autocommit_block` since Neon's
control plane can silently drop a role created inside a larger multi-statement
transaction).

## Setup

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
cp .env.example .env   # already done for you locally; edit if needed
```

The app connects to Postgres as a **restricted, non-superuser role**
(`rexy_app`), not the `postgres`/`neondb_owner` admin user — Postgres RLS is
silently bypassed for superusers/table owners, so this is required for the
isolation policies to actually mean anything. Alembic still runs as
`POSTGRES_USER` since DDL needs owner privileges; migration `0002` creates
the `rexy_app` role, grants it DML-only privileges, and enables RLS.

```bash
./.venv/bin/alembic upgrade head          # creates schema, rexy_app role, RLS policies, seeds roles
./.venv/bin/python -m scripts.seed_admin  # creates the initial admin user + org (idempotent)
```

Seeded admin: `admin@bemantis.com` / the password in `.env`'s
`SEED_ADMIN_PASSWORD` — also a platform superuser (`/api/v1/admin/*`).

## Run

```bash
./.venv/bin/uvicorn app.main:app --reload
```

- Docs: http://127.0.0.1:8000/docs
- Health/readiness: `/health`, `/ready`

## Multi-tenancy

Every request to a tenant-scoped route must send an `X-Organization-Id`
header alongside the `Authorization: Bearer <token>` header. The API
verifies the caller is an active member of that organization, then sets a
Postgres session variable (`app.current_org_id`) so RLS enforces the same
boundary at the database layer, independent of any application-layer bug.
See `app/core/deps.py` and `alembic/versions/dbf75d8ad92d_*`.

## Tests

```bash
./.venv/bin/python -m pytest
```

Integration tests spin up a real, throwaway `rexy_test` database (migrated
via Alembic) rather than mocking the ORM — per §27 of the spec. Postgres
`postgres` credentials in `.env` are reused to create/drop it.

## What's stubbed (by design, not by accident)

| Area | Status | Why |
|---|---|---|
| Meta OAuth exchange, page discovery, real publishing | `NotImplementedError` / `501` | Needs a registered Meta App + App Review (§6c) |
| WordPress connect/test | **Real** (`/wp-json/wp/v2/users/me` check) | Needs no third-party review |
| Stripe billing/webhooks | `501` | No Stripe account configured |
| AI content generation | **Real, mock provider** | `MockAIProvider` implements the same `AIProvider` protocol a real OpenAI/Anthropic/Gemini provider would — swap it in `app/api/v1/content.py` without touching routes |
| Video processing (§15) | Not built | Needs FFmpeg pipeline + object storage, MVP-3 per spec |
| Background workers/Celery (§21) | Not built | `POST /publications/{id}/publish` explicitly returns 501 instead of leaving jobs stuck |
| OpenTelemetry/Prometheus export (§22) | Placeholder `/metrics` | Needs a collector endpoint to export to |

Everything else in the API structure (§18) is implemented and exercised by
the manual smoke test used to build this: register → create org → create
client → set brand profile → generate content → approve → schedule →
appears on the calendar → publication job created, plus verified two-tenant
data isolation.
