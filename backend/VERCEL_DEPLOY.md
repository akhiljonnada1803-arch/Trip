# TripLedger Backend — Vercel + Supabase Deployment Guide

## 1. Supabase Setup (Manual)

1. Create a new Supabase project (recommended region: `ap-south-1` Mumbai).
2. Under **Storage**, create two **private** buckets (Public = OFF):
   - `trip-memories` — max file size `2 MB`, allowed MIME: `image/jpeg`, `image/png`, `image/webp`.
   - `trip-tickets` — max file size `5 MB`, allowed MIME: `application/pdf`, `image/jpeg`, `image/png`, `image/webp`.
3. Under **Database → Connection string**, copy two URLs:
   - **Transaction Pooler (port `6543`)** → use for Vercel `DATABASE_URL`.
   - **Direct / Session Pooler (port `5432`)** → use ONLY when running Alembic migrations (`MIGRATION_DATABASE_URL`).
4. Run Alembic migrations **once** from a trusted machine/CI (never inside Vercel runtime):
   ```powershell
   $env:MIGRATION_DATABASE_URL="postgresql://postgres.<ref>:<password>@<host>:5432/postgres"
   $env:DATABASE_URL=$env:MIGRATION_DATABASE_URL
   Set-Location c:\PROJECTS\TripLedger\backend
   .\.venv\Scripts\alembic.exe upgrade head
   ```
5. Enable Row-Level Security (RLS) on every application table in `public` with **no** permissive policies for `anon`/`authenticated` (FastAPI connects via the Postgres role directly).

## 2. Vercel Project Setup (Manual)

1. Import the repository in Vercel.
2. Set **Root Directory** to `backend`.
3. Set **Python Version** to `3.12` (matches `backend/.python-version`).
4. Add **Production Environment Variables** (never commit secrets):

| Variable | Value / Notes |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | Supabase **Transaction Pooler** URL (port `6543`) |
| `MIGRATION_DATABASE_URL` | Supabase **Direct / Session Pooler** URL (port `5432`, migrations only) |
| `DB_NULL_POOL` | `true` (auto-enabled when `ENVIRONMENT=production`) |
| `JWT_SECRET` | Random secret ≥ 32 chars (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `CORS_ORIGINS` | Explicit comma-separated HTTPS origin(s), e.g. `https://tripledger-api.vercel.app` (no `*`) |
| `CORS_ALLOW_CREDENTIALS` | `false` |
| `DEV_RETURN_RESET_TOKEN` | `false` |
| `SUPABASE_URL` | `https://<project-ref>.supabase.co` |
| `SUPABASE_SERVICE_ROLE_KEY` | Server-side service-role key (NEVER in Android APK) |
| `SUPABASE_MEMORIES_BUCKET` | `trip-memories` |
| `SUPABASE_TICKETS_BUCKET` | `trip-tickets` |
| `MEDIA_UPLOAD_URL_TTL_SECONDS` | `300` |
| `MEDIA_DOWNLOAD_URL_TTL_SECONDS` | `900` |

*Leave `SUPABASE_JWT_SECRET` unset when using standalone FastAPI auth.*

5. Deploy and verify:
   - `GET https://<your-domain>.vercel.app/health` → `200 {"status":"ok","service":"tripledger-api"}`
   - `GET https://<your-domain>.vercel.app/health/ready` → `200 {"status":"ready","database":"ok"}`
   - `POST https://<your-domain>.vercel.app/auth/recover` → confirms `reset_token` is **not** returned.

## Notes
- Local SQLite development (`uvicorn app.main:app --host 127.0.0.1 --port 8000`) and Docker (`docker-compose.yml`) continue to work unchanged.
- Media binaries upload/download directly between Android and Supabase Storage via signed URLs, bypassing Vercel's 4.5 MB payload limit and read-only filesystem.
