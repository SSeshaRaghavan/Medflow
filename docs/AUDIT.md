# MedFlow Pre-Deployment Audit (`docs/AUDIT.md`)

**Date:** 2026-12-03  
**Branch:** `deploy/cloud-setup` (branched from `main` at `b648e53`)  
**Scope:** Read-only repository audit ahead of cloud deployment, performance optimization, Razorpay test-mode integration, and security hardening. No application code was modified during this phase.

---

## 1. Repository Structure & Versions

### Directory Overview
```text
Medflow/
├── backend/                  # Django REST API
│   ├── accounts/             # Custom User, DoctorProfile, PatientProfile, OTPVerification
│   ├── appointments/         # Triage/matching, booking, queue tracking, chat, ratings, revenue
│   ├── medflow/              # Settings, URLs, WSGI, ASGI
│   ├── notifications/        # In-app notifications
│   ├── prescriptions/        # E-prescription + ReportLab PDF generation
│   ├── records/              # MedicalRecord + HealthVaultItem
│   ├── tests/                # 7 test modules (26 tests total)
│   ├── Dockerfile            # Python 3.12-slim container image
│   ├── gunicorn_conf.py      # Sync worker config (bound to 127.0.0.1:8000)
│   ├── requirements.txt      # Minimum-version pins (>=), incomplete for ASGI/Channels
│   └── seed_demo_data.py     # Standalone demo seeder (not yet a manage.py command)
├── frontend/                 # React SPA (Create React App, NOT Vite)
│   ├── public/index.html     # Single HTML entrypoint (no manifest.json or service worker yet)
│   ├── src/
│   │   ├── api/              # Axios client + endpoint helpers
│   │   ├── components/       # Chat room, prescription workspace, notifications, theme toggle
│   │   ├── contexts/         # AuthContext, ThemeContext
│   │   └── pages/            # Landing, Auth, Patient, Doctor, Admin, Payment, AccessDenied
│   ├── Dockerfile            # Multi-stage Node 20 + Nginx image
│   ├── nginx.conf            # SPA fallback + /healthz static stub
│   └── package.json          # Lockfile (package-lock.json) present
├── deploy/                   # systemd unit template (medflow-backend.service)
├── nginx/medflow.conf        # Reverse-proxy config for VM deployment
└── docker-compose.prod.yml   # Postgres 16 + Redis 7 + backend + frontend
```

### Runtime & Key Packages (Verified)
| Layer | Tool / Package | Current Version | Notes |
|---|---|---|---|
| Python | `python` (venv) | `3.15.2` | `backend/Dockerfile` uses `python:3.12-slim-bookworm` |
| Backend Framework | `Django` | `5.1.4` | Installed in `backend/venv` |
| API & Auth | `djangorestframework`, `djangorestframework-simplejwt` | `3.15.2`, `5.3.1` | JWT with token blacklisting |
| Filtering & CORS | `django-filter`, `django-cors-headers` | `24.3`, `4.6.0` | |
| Database Driver | `psycopg` / `psycopg-binary` | `3.3.7` | PostgreSQL (`sqlite3 :memory:` during `manage.py test`) |
| PDF & Imaging | `reportlab`, `pillow` | `5.1.0`, `13.0.0` | `requirements.txt` specifies `>=4.2.5`, mismatch with installed `5.1.0` |
| Config / WSGI | `python-decouple`, `gunicorn`, `uvicorn` | `3.8`, `N/A` in freeze | `gunicorn` & `uvicorn` are in `requirements.txt` (`>=`), not in local Windows venv |
| Node / npm | `node` / `npm` | `v26.13.0` / `11.20.0` | |
| Frontend Framework | `react`, `react-router-dom`, `react-scripts` | `18.3.1`, `6.28.0`, `5.0.1` | Uses **CRA (`react-scripts`)**, not Vite; `lucide-react` `0.469.0`, `tailwindcss` `3.4.17` |

**Dependency gaps found:**
- `backend/requirements.txt` uses `>=` lower bounds instead of exact `==` pins, and references `gunicorn`/`uvicorn` without `whitenoise`, `dj-database-url`, `django-storages`, `boto3`, `razorpay`, or `sentry-sdk`.
- `backend/medflow/asgi.py` imports `channels.routing` and `channels.auth`, and `settings.py` configures `channels_redis.core.RedisChannelLayer`, yet neither `channels` nor `channels-redis` is installed or listed in `requirements.txt`. (`appointments/routing.py` has `websocket_urlpatterns = []`; chat currently uses HTTP polling.)

---

## 2. Configuration, Secrets, Auth, CORS, Static & Media Handling

- **Settings layout:** Single `backend/medflow/settings.py` file (not yet split into `base.py` / `dev.py` / `prod.py`).
- **Database config:** Uses `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` individually via `python-decouple` rather than `DATABASE_URL` (`dj-database-url`). No `CONN_MAX_AGE` or `sslmode=require` is set. Test runs switch to in-memory SQLite (`if 'test' in sys.argv`).
- **Secrets & Git history scan:**
  - `.env` is ignored in `.gitignore` and **was never committed** to git history (`git log --all --name-only` shows only `.env.production.example` files).
  - Local `backend/.env` has `DEBUG = True` and a 64-char `SECRET_KEY` starting with `django-insecure-`.
  - **Hardcoded placeholder credentials/defaults exist in repo files:**
    - `docker-compose.prod.yml` line 10: fallback `POSTGRES_PASSWORD: ${DB_PASSWORD:-SecureProductionPassword123!}`
    - `backend/.env.production.example`: example `SECRET_KEY` and `DB_PASSWORD=SecureProductionPassword123!`
    - `backend/medflow/settings.py` line 75: fallback `'PASSWORD': config('DB_PASSWORD', default='medflow_pass')`
    - `backend/create_db.sql` line 4: `CREATE USER medflow_user WITH PASSWORD 'medflow_pass';`
- **CORS & Security Headers:**
  - `CORS_ALLOWED_ORIGINS` defaults to `'http://localhost:3000'` when unset; `CORS_ALLOW_CREDENTIALS = True`.
  - `CSRF_TRUSTED_ORIGINS` is **not configured**.
  - `SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')` is set, while `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, and `SECURE_HSTS_SECONDS` all default to `False`/`0`.
  - `python manage.py check --deploy` currently reports **6 warnings** (`W004`, `W008`, `W009`, `W012`, `W016`, `W018`).
- **Authentication:**
  - DRF defaults to `JWTAuthentication` + `SessionAuthentication` with `IsAuthenticated` globally.
  - `SIMPLE_JWT`: 2h access token, 7d refresh token with rotation and blacklisting.
  - **No login/OTP rate limiting (`DEFAULT_THROTTLE_CLASSES` / `DEFAULT_THROTTLE_RATES`) is configured.**
- **Static & Media files:**
  - `STATIC_ROOT = BASE_DIR / 'staticfiles'`; **WhiteNoise is missing**, so Django cannot serve static files directly in a container without an external Nginx volume.
  - `MEDIA_ROOT = BASE_DIR / 'media'` (local disk) served via `django.conf.urls.static.static(...)` in `medflow/urls.py`. Prescription PDFs (`Prescription.pdf_file`) use `.path` directly in `PrescriptionDownloadPDFView`, which will fail on S3/object storage. `HealthVaultItem` stores `file_url` as a plain `CharField(max_length=500)` rather than managed private object storage.
- **Hard-coded URLs & Frontend Env:**
  - `frontend/src/api/client.js` hardcodes `baseURL: '/api'` and `/api/auth/token/refresh/`, relying on `"proxy": "http://localhost:8000"` in `frontend/package.json`. It ignores `REACT_APP_API_URL` (listed in `frontend/.env.production.example`), so deploying the frontend to a separate CDN (e.g., Vercel) from the backend API will fail until fixed.
  - `backend/gunicorn_conf.py` binds to `127.0.0.1:8000` (fails in Docker where container must bind `0.0.0.0:$PORT`) and hardcodes `/var/log/medflow/...` file paths that do not exist inside the container.
  - Missing `/health/` endpoint in Django (`frontend/nginx.conf` has `/healthz`, Django has none).

---

## 3. Performance, Queries, Indexes, Bundles & Assets

### Backend Query & Pagination Findings
1. **N+1 in Doctor Matching (`backend/appointments/services.py`):**
   - `match_and_rank_doctors` (lines 44–46) iterates over `eligible_doctors` and calls `calculate_doctor_wait_time(doc, today)` per doctor, running **2 `COUNT(*)` queries per doctor** (`2N + 1` queries). *(Can be replaced with a single annotated/grouped query while keeping the exact scoring/sorting logic intact.)*
2. **N+1 in Workload Analytics (`backend/appointments/analytics.py`):**
   - `get_workload_analytics` (lines 15–63) loops over all active doctors and runs ~6 queries per doctor (plus 1 query per specialty in a second loop).
3. **Full-Table Python Sum in Revenue Analytics (`backend/appointments/views.py` lines 599–604):**
   - `AdminRevenueAnalyticsView` evaluates `paid_appointments` across 5 separate Python list comprehensions instead of one SQL `.aggregate(Sum(...), Count(...))` query.
4. **Sequential `.count()` Queries (`backend/accounts/views.py`):**
   - `DoctorWorkspaceStatsView` (lines 195–216) executes 4 separate `.count()` queries; `AdminStatsView` (lines 251–256) executes 6 `.count()` queries.
5. **Unpaginated List Endpoints:**
   - `MatchDoctorsView` (`appointments/views.py:36`) — returns all ranked doctors unpaginated.
   - `DoctorQueueListView` (`appointments/views.py:209`) — returns full daily list without pagination.
   - `ConsultationChatView.get` (`appointments/views.py:428`) — returns all chat messages unpaginated.
   - `AdminRevenueAnalyticsView` slices `recent_transactions` to `[:20]` without pagination metadata.
6. **Missing Database Indexes:**
   - `Appointment` has 4 indexes from `0004` (`scheduled_date+status`, `doctor+scheduled_date`, `patient+scheduled_date`, `status`), **but** is missing indexes on `created_at` (used in `ordering = ['queue_number', 'created_at']`) and `payment_status` (filtered in `AdminRevenueAnalyticsView`).
   - `User` (`role`, `is_active`) and `DoctorProfile` (`specialty`, `availability_status`, `is_verified`, `is_accepting_patients`, `is_vacation_mode`) lack explicit indexes used heavily in matching/filtering.
   - `MedicalRecord` (`patient`, `created_at`), `HealthVaultItem` (`patient`, `shared_with_doctor_until`), `Prescription` (`patient`, `doctor`, `created_at`), `Notification` (`recipient`, `is_read`, `created_at`) have default FK indexes but lack composite `(owner, created_at)` / `(recipient, is_read)` indexes.

### Frontend Bundle, PWA & Assets
- **Baseline Production Build (`npm run build` via `react-scripts 5.0.1`):**
  - `main.1fef24aa.js`: **83.48 kB (gzip)**
  - Lazy chunks already split via `React.lazy`/`Suspense` in `App.js`: `24.48 kB`, `17.09 kB`, `13.42 kB`, `9.15 kB`, `6.93 kB`, `5.25 kB`, `4.98 kB`, `4.51 kB`, `4.35 kB`, `3.13 kB`, `1.97 kB`
  - CSS (`main.4e5e306e.css`): **10.83 kB (gzip)**
- **Images & Static Assets:** Zero `.png`/`.jpg`/`.svg`/`.webp`/`.ico` files in `frontend/src` or `frontend/public`.
- **PWA Gaps:** No `manifest.json`, no app icons (192x192 / 512x512), and no service worker registered yet; `frontend/src/api/client.js` does not clear cache storage on logout.

---

## 4. Existing Tests & How to Run Them

All 7 test files live under `backend/tests/`:
- `test_concurrent_booking.py`
- `test_features_phase8.py`
- `test_matching_performance.py`
- `test_phase9_features.py`
- `test_prescriptions_audit.py`
- `test_realtime_queue.py`
- `test_role_security.py`

**How to run (PowerShell, Windows):**
```powershell
backend\venv\Scripts\python.exe backend/manage.py test backend/tests
```
**Baseline result (2026-12-03):** `Ran 26 tests in 19.899s — OK` (uses in-memory SQLite when `'test' in sys.argv`).

**Frontend build check:**
```powershell
cd frontend
npm run build
```
**Baseline result (2026-12-03):** `Compiled successfully` with 0 errors and 0 warnings.

---

## 5. Prioritized Risk List (Security → Reliability → Performance)

### Priority 1 — Security (Must fix before any public or client demo)
1. **Critical: Unauthenticated Social Login Bypass & Auto-Verified Doctor Creation (`accounts/views.py:26-78`):** `SocialLoginView` is `AllowAny`, accepts a raw `email` and `role` in JSON with **zero OAuth token verification**, issues valid JWTs for any existing account (including admins), and creates new doctors with `is_verified=True`.
2. **Critical: Client-Trusted Payment Amount & Missing Ownership Check (`appointments/views.py:462-489`):** `ProcessPaymentView` trusts `amount` from `request.data` and overwrites `appointment.consultation_fee` without verifying `request.user == appointment.patient` or verifying a Razorpay order/signature.
3. **High: OTP Codes Exposed in API Response & Unthrottled (`accounts/views.py:343-402`):** `SendOTPView` returns `dev_mobile_otp` and `dev_email_otp` unconditionally in JSON (even when `DEBUG=False`), with no expiry check or rate limiting.
4. **High: Cross-Patient / Cross-Doctor Authorization Gaps:**
   - `HealthVaultListView` (`records/views.py:84-91`) lets any doctor read a patient's shared Health Vault items by `patient_id` without verifying an `Appointment` relationship with that patient.
   - `MutualRatingView.get` (`appointments/views.py:583-589`) allows any authenticated user who knows an appointment UUID to read `MutualRating` including `doctor_internal_notes`.
5. **High: JWT Passed in Query String (`prescriptions/views.py:125-145`):** `PrescriptionDownloadPDFView` (`AllowAny`) accepts `?token=<jwt>`, which leaks bearer tokens into server/proxy/CDN logs.
6. **Medium: Production Config & Rate Limiting Gaps:** Single `settings.py`, `CSRF_TRUSTED_ORIGINS` unset, default `SECRET_KEY` prefix `django-insecure-` locally, hardcoded fallback passwords in `docker-compose.prod.yml` and `settings.py`, no DRF throttling on login/OTP, and no audit log model for sensitive record/prescription views.

### Priority 2 — Reliability (Must fix for cloud & bad-network client demos)
1. **High: Frontend API URL Hardcoded to `/api` (`frontend/src/api/client.js:3,31`):** Breaks decoupled CDN frontend + cloud API deployment (`REACT_APP_API_URL` / `VITE_API_URL` not wired).
2. **High: Local Disk Media & `.path` Usage (`records`, `prescriptions`):** Ephemeral container disks lose uploaded files/PDFs on redeploy; `PrescriptionDownloadPDFView` calls `.pdf_file.path`, which crashes with S3/object storage.
3. **High: Container & Static Files Gaps:** No `WhiteNoise`, `gunicorn_conf.py` binds to `127.0.0.1` and logs to `/var/log/medflow/`, `backend/Dockerfile` runs as root without a `HEALTHCHECK`, no `/health/` DB-checked endpoint, and `asgi.py` imports `channels` despite `channels` missing from `requirements.txt`.
4. **Medium: Cancellation Time-Window Hardcoded (`appointments/views.py:517`):** `CancelAppointmentRefundView` hardcodes `time_diff_hours = 2.0`, and `CancelAppointmentView` ignores the 1-hour cutoff entirely.
5. **Medium: No PWA Manifest, Icons, or Service Worker:** App is not yet installable and lacks app-shell caching / logout cache clearing for unreliable demo networks.
6. **Medium: Unhandled `DoesNotExist` (`records/views.py:47`):** `MedicalRecordListView.perform_create` raises a 500 error if `patient_id` is invalid.

### Priority 3 — Performance
1. **N+1 Queries in Matching & Analytics:** `match_and_rank_doctors` (`2N + 1` queries) and `get_workload_analytics` (`~6N` queries).
2. **Python-side Aggregations:** `AdminRevenueAnalyticsView` pulls all paid rows into Python 5 times instead of SQL `Sum`/`Count`.
3. **Unpaginated Endpoints:** `MatchDoctorsView`, `DoctorQueueListView`, and `ConsultationChatView` return unbounded lists.
4. **Missing DB Pooling & Composite Indexes:** No `CONN_MAX_AGE` configured; missing indexes on `DoctorProfile` filter fields, `Appointment.created_at`/`payment_status`, and `Notification`/`MedicalRecord`/`HealthVaultItem` lookup pairs.
