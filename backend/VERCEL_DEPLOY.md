# TripLedger Backend — Vercel + Supabase PostgreSQL + Google Drive Deployment Guide

## 1. Supabase PostgreSQL Setup (Database Only)

1. Create a Supabase project (recommended region: `ap-south-1` Mumbai).
2. Under **Database → Connection string**, copy two URLs (both with `?sslmode=require`):
   - **Transaction Pooler (port `6543`)** → use for Vercel `DATABASE_URL`.
   - **Session Pooler / Direct (port `5432`)** → use ONLY for Alembic migrations (`MIGRATION_DATABASE_URL`).
3. Run Alembic migrations **once** from a trusted machine/CI (never inside Vercel runtime):
   ```powershell
   $env:MIGRATION_DATABASE_URL="postgresql://postgres.<ref>:<password>@<host>:5432/postgres?sslmode=require"
   Set-Location c:\PROJECTS\TripLedger\backend
   .\.venv\Scripts\alembic.exe upgrade head
   ```
4. Enable Row-Level Security (RLS) on every application table in `public` with **no** permissive policies for `anon`/`authenticated`.

## 2. Google Cloud OAuth 2.0 Setup (Organizer-Owned Google Drive)

1. Create a Google Cloud project and enable **Google Drive API**.
2. Configure **OAuth consent screen** (External / Testing while sharing with friends, add test users).
3. Add **only** the least-privilege scope: `https://www.googleapis.com/auth/drive.file`.
4. Create an **OAuth 2.0 Web Application** client ID with authorized redirect URI:
   - `https://<your-vercel-domain>.vercel.app/drive/oauth/callback`
5. Generate a Fernet encryption key locally (never commit it):
   ```powershell
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

## 3. Vercel Project Setup

1. Import the repository in Vercel with **Root Directory = `backend`** and **Python 3.12**.
2. Add **Production Environment Variables** (never commit secrets):

| Variable | Value / Notes |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | Supabase Transaction Pooler URL (port `6543`, `?sslmode=require`) |
| `DB_NULL_POOL` | `true` |
| `JWT_SECRET` | Random secret ≥ 32 chars |
| `CORS_ORIGINS` | Explicit comma-separated HTTPS origin(s), no `*` |
| `CORS_ALLOW_CREDENTIALS` | `false` |
| `DEV_RETURN_RESET_TOKEN` | `false` |
| `GOOGLE_OAUTH_CLIENT_ID` | Google Cloud OAuth client ID |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Google Cloud OAuth client secret (server-side ONLY) |
| `GOOGLE_OAUTH_REDIRECT_URI` | `https://<your-vercel-domain>.vercel.app/drive/oauth/callback` |
| `DRIVE_TOKEN_ENCRYPTION_KEY` | Fernet key (encrypts organizer refresh tokens at rest) |
| `GOOGLE_DRIVE_ROOT_FOLDER_NAME` | `TripLedger` |

3. Deploy and verify:
   - `GET https://<your-domain>.vercel.app/health` → `200 {"status":"ok","service":"tripledger-api"}`
   - `GET https://<your-domain>.vercel.app/health/ready` → `200 {"status":"ready","database":"ok"}`
   - `POST https://<your-domain>.vercel.app/auth/recover` → confirms `reset_token` is **not** returned.

## Notes
- Uploads use Google Drive **resumable upload sessions** directly from Android, bypassing Vercel's 4.5 MB request payload limit.
- Downloads use authenticated server-side streaming (`GET /trips/{trip_id}/{memories|tickets}/{id}/content`) with HTTP `Range` support capped at **2 MB per response**, accommodating 5 MB PDFs cleanly under Vercel's response limit.
- Media credentials and refresh tokens never leave the backend.
