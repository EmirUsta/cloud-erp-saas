# Cloud ERP SaaS

A multi-tenant pre-accounting and commercial management system for Turkish small businesses and their accountants (mali müşavir). Backend in FastAPI and PostgreSQL, frontend in Next.js.

The domain is Turkish bookkeeping, so module names, UI text and `docs/` are in Turkish. Code structure and this README are in English.

## Status

This is a working codebase with a large automated test suite, not a launched product. It has no paying users and has never run in production.

- The e-invoice provider defaults to a **mock**. A Nilvera adapter exists but was written from the provider documentation and has not been exercised against the live service.
- Payment, SMTP and VPS deployment are configured through templates only.

## What it does

30 backend modules under `backend/app/modules`, including:

- Accounts (`cari`), stock, cash and bank, cheques and promissory notes, quotes, delivery notes, retail
- Invoicing with Turkish tax rules (VAT, withholding, stamp tax) and exchange rates
- E-invoice and e-waybill (UBL-TR) generation, validated against the official XSD and Schematron rules
- Incoming invoice inbox, marketplace and bank imports, data export
- Accountant portal with read-only access to a client's books
- KVKK (Turkish data protection law) tooling, audit log, subscriptions, support tickets

## Architecture

- **Multi-tenancy**: every tenant-owned table has PostgreSQL Row-Level Security. The request sets `app.tenant_id` with `set_config(..., true)` inside the transaction, and policies compare rows against it. The application connects as a non-owner role so policies cannot be bypassed by accident.
- **Money**: `Decimal` arithmetic with explicit rounding in `app/domain/money.py` and `tax.py`. No floats.
- **Auth**: bcrypt password hashing, short-lived JWT access tokens, server-side sessions, TOTP two-factor, per-route rate limits (Redis when configured), encrypted secrets at rest (`core/secretbox.py`).
- **E-invoice**: `EfaturaProvider` is a protocol. `MockProvider` is allowed only in `development` and `test` environments. `NilveraProvider` is the real adapter.
- **Migrations**: 62 Alembic revisions. RLS policies are part of the migration history.
- **Frontend**: Next.js 16 (App Router), React 19, TypeScript, 71 pages.

## Tests

| Layer | Tool | Size |
|---|---|---|
| Backend | pytest, real PostgreSQL | about 1,160 test functions |
| End to end | Playwright | 46 spec files |

CI (`.github/workflows/ci.yml`) runs pip-audit, migrations, a single-head and model-drift check, and the backend suite against a PostgreSQL service container, plus a TypeScript check and build for the frontend.

## Run locally

Requires Docker and Docker Compose.

```bash
cp .env.example .env
python -c "import secrets;print(secrets.token_urlsafe(48))"
```

Put the generated value into `JWT_SECRET` in `.env`, then:

```bash
docker compose up -d
docker compose exec backend alembic upgrade head
```

| Service | Address |
|---|---|
| API | http://localhost:8002 (docs at `/docs`) |
| PostgreSQL | 127.0.0.1:5435 |
| Redis | 127.0.0.1:6381 |

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Backend tests need a PostgreSQL database and a separate non-owner role for the application connection, as in `.github/workflows/ci.yml`:

```bash
cd backend
pip install -r requirements-dev.txt
export APP_ENV=development JWT_SECRET=<any 32+ char string> REDIS_URL=""
export DATABASE_URL=postgresql+asyncpg://erp:erp@localhost:5432/erp
export DATABASE_URL_APP=postgresql+asyncpg://app_rw:app_rw@localhost:5432/erp
export APP_DB_PASSWORD=app_rw
alembic upgrade heads
pytest
```

End-to-end tests need a running stack. Set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` if you want to use a specific Chromium, and `E2E_EMAIL_LOG` if a test reads verification links from the backend log (`EMAIL_BACKEND=console`, development only).

`backend/scripts/demo_hesap.py` seeds a demo company with generated data and writes the generated credentials to a local `DEMO_HESAP.md`, which is git-ignored.

## Layout

```
backend/
  app/
    core/       auth, RLS helpers, rate limiting, email, queue
    domain/     money, tax, UBL-TR, identifiers
    modules/    one package per business area
  alembic/      migrations
  tests/
frontend/
  app/          Next.js routes
  components/
  e2e/          Playwright specs
deploy/         production compose, Caddy, backup and restore scripts
docs/           deployment and operations notes (Turkish)
```

## Known limits

- No real e-invoice provider has been verified end to end.
- The test suite runs on a single PostgreSQL version (16). Other versions are untested.
- No load testing has been done.
