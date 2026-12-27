# TripLedger

Group travel expense, advance, and settlement management app built from [prd](prd) (MVP v1.0).

## Layout

- `backend/` — FastAPI + SQLAlchemy 2 + Alembic + Pydantic v2 + deterministic integer-paise financial engine (`app/finance.py`) + PostgreSQL/SQLite support + optional Supabase Auth JWT verification.
- `android/` — Kotlin + Jetpack Compose + Material 3 + MVVM + Room + Retrofit + Hilt + WorkManager + DataStore offline-first Android app (`domain/FinanceEngine.kt`).
- `docker-compose.yml` — PostgreSQL 16 + FastAPI stack for local Postgres deployment.

## Financial Engine Rules

- All amounts are stored and calculated in **integer paise** (no floating point).
- Percentages use **integer basis points** (`10000` = `100.00%`).
- Deterministic largest-remainder rounding with ascending participant ID tie-breaker.
- Net balance = `paid - share + confirmed_repayments_sent - confirmed_repayments_received` (sum always equals `0`).
  - *Note:* PRD §7.8 swaps the `+`/`-` signs on repayments; both backend and Android use the financially accurate sign convention so sending a repayment moves a negative balance up toward `0` and receiving one moves a positive balance down toward `0`.
- Planned expenses (commitments) and advances (contributions) are tracked separately from actual expenses and excluded from net balances to prevent double-counting.
- Only receiver-confirmed repayments update settlement balances.
- Posted financial records are corrected with optimistic versioning and audit entries (or reversed via linked refunds / voided with a reason), never silently deleted.

## Run Backend Locally (Zero-setup SQLite)

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000 --reload
```

API docs: `http://localhost:8000/docs`

### Backend Tests & Migrations

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\alembic.exe upgrade head
```

### Run with PostgreSQL / Supabase

Set environment variables in `backend/.env` (or via Docker Compose):

- `DATABASE_URL` — e.g. `postgresql+psycopg://USER:PASS@HOST:5432/DB`
- `JWT_SECRET` — strong random secret for standalone tokens
- `SUPABASE_JWT_SECRET` — optional; when set, Supabase Auth Bearer JWTs are accepted
- `DEV_RETURN_RESET_TOKEN` — set to `false` in production once SMTP/Supabase recovery email is wired

```powershell
docker compose up --build
```

## Run Android App

Open `android/` in Android Studio or build from the command line:

```powershell
cd android
gradle testDebugUnitTest assembleDebug   # or use Android Studio / Gradle 8.9 wrapper
```

- Default server URL is `http://10.0.2.2:8000/` (Android emulator loopback).
- For a physical device on the same Wi-Fi, tap the Server icon on the Login screen (or in Profile) and enter your PC's LAN URL (e.g. `http://192.168.1.10:8000/`).

## Deferred / Shortcuts

- Deferred per PRD §13: Google Drive media gallery, bookings, UPI automation, FCM notifications, advanced analytics, guest billing, Supabase Realtime push.
- Production hardening notes before store release: switch `SessionStore` token storage to EncryptedSharedPreferences/Keystore, wire SMTP or Supabase Auth for password recovery emails (`DEV_RETURN_RESET_TOKEN=false`), disable `android:usesCleartextTraffic` with HTTPS.
