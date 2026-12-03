# MedFlow Security & Privacy Review (`docs/SECURITY.md`)

> **Disclaimer:** This document records concrete technical controls implemented and verified in code, alongside gaps that remain before storing any real patient data. **MedFlow does NOT claim regulatory compliance** with India's Digital Personal Data Protection (DPDP) Act 2023, ABDM Health Data Management Policy, or any healthcare standard; all legal/compliance obligations must be reviewed with a qualified legal and security advisor before live launch with real users.

---

## 1. Controls Implemented & Verified

### Transport, Headers & Cookies
- **HTTPS & HSTS (`medflow/settings/prod.py`):** Forces `DEBUG=False`, `SECURE_SSL_REDIRECT=True`, `SECURE_PROXY_SSL_HEADER`, `SECURE_HSTS_SECONDS=31536000` (with subdomains + preload), `SESSION_COOKIE_SECURE=True`, `SESSION_COOKIE_HTTPONLY=True`, `CSRF_COOKIE_SECURE=True`, `CSRF_COOKIE_HTTPONLY=True`, `X_FRAME_OPTIONS='DENY'`, and strict explicit `CORS_ALLOWED_ORIGINS` + `CSRF_TRUSTED_ORIGINS` (wildcards rejected at startup).
- **`manage.py check --deploy`:** Verified 0 critical warnings with production settings.

### Authentication, Rate Limiting & Session Hygiene
- **Password Hashing:** Django PBKDF2 SHA-256 (`AUTH_PASSWORD_VALIDATORS` enforced on registration/password change).
- **JWT Lifetimes & Blacklisting:** 2-hour access tokens, 7-day rotating refresh tokens with server-side blacklisting on logout (`LogoutView`).
- **Rate Limiting (`ScopedRateThrottle`):** Throttles login (`10/min`) and OTP send/verify (`6/min`) endpoints.
- **Hardened `SocialLoginView`:** Disabled unverified social login when `DEMO_MODE=False` (`501`), blocks `admin` role provisioning or admin email takeover (`403`), and sets `is_verified=False` on newly created doctor accounts.
- **OTP Hygiene (`SendOTPView` / `VerifyOTPView`):** Uses `secrets.randbelow`, hides `dev_*_otp` fields when `DEBUG=False` and `DEMO_MODE=False`, and expires OTPs after 10 minutes.
- **No Query-String Tokens:** Removed `?token=` JWT query-parameter support from `PrescriptionDownloadPDFView` so bearer tokens never enter web/proxy access logs.
- **Client-Side Logout Cleanup:** Clears `localStorage`, `sessionStorage`, `window.caches`, and signals the Service Worker (`CLEAR_CACHES`) so no user/patient data persists after logout. Service worker explicitly never caches `/api/`, `/health/`, `/admin/`, `/media/`, or `Authorization` requests.

### Role-Based Access Control (RBAC) & Audit Logging
- **Server-Side Ownership & Role Checks (verified in `backend/tests/test_role_security.py`):**
  - Unauthenticated requests to protected endpoints return `401`.
  - Cross-role access (`patient` ↔ `doctor` ↔ `admin`) returns `403`.
  - Doctors can only access `MedicalRecord` and shared `HealthVaultItem` entries for patients with whom they have an active/past `Appointment` (`403` otherwise).
  - `MutualRatingView.get` blocks non-participants (`403`) and strips `doctor_internal_notes` and doctor evaluation scores when viewed by a patient.
  - `Payment` creation/verification restricts appointment payments to `appointment.patient == request.user` (`403` otherwise), computes amounts strictly server-side, and verifies Razorpay HMAC signatures.
- **Record Access Audit Trail (`records.RecordAccessLog`):** Records actor ID, action (`view_record`, `create_record`, `view_shared_vault`, `share_vault_enabled`, `download_rx_pdf`, etc.), resource ID, target patient UUID, IP address, and timestamp — **with zero clinical notes or PII stored in log fields**.
- **Error Monitoring PII Scrubbing:** Sentry integration strips `request.data`, cookies, `Authorization` headers, `X-Razorpay-Signature`, and `user` context (`send_default_pii=False`).

### Storage & Encryption
- **Database in Transit & at Rest:** Managed PostgreSQL requires `sslmode=require`; encryption at rest is provided by the managed database/storage provider (verify provider disk encryption settings before enabling real data).
- **Private Media Bucket:** `django-storages` S3 backend uses private ACL (`AWS_DEFAULT_ACL=None`) and 300-second short-lived pre-signed URLs.

---

## 2. Dependency Vulnerability Scan Results (2026-12-03)

* **Python (`pip-audit -r backend/requirements.txt`):** **`No known vulnerabilities found`** (upgraded `Django` `5.1.4` → `5.2.20` LTS, `djangorestframework` `3.15.2` → `3.18.3`, and `djangorestframework-simplejwt` `5.3.1` → `5.5.1`).
* **Frontend (`npm audit` in `frontend/`):** **2 remaining advisories** (1 moderate, 1 high) on `react-router` / `react-router-dom` `6.28.0` (upgrade path to `react-router-dom@7.18.7` is a major version bump; scheduled for regression testing before production launch).

---

## 3. Gaps Still Open Before Real Patient Data Launch

1. **Field-Level Encryption at Rest:** `MedicalRecord` clinical notes, `Prescription.diagnosis`, and `HealthVaultItem` files are protected by DB/bucket encryption at rest and RBAC, **not** application-layer envelope/field encryption (e.g., KMS-backed AES-GCM). Add field-level encryption if storing real clinical notes.
2. **Real OAuth Token Verification:** `SocialLoginView` currently uses `DEMO_MODE` quick-sign-in; before enabling social login in production, verify Google/Apple/Microsoft ID tokens against provider JWKS endpoints.
3. **Real SMS/Email OTP Transport:** `SendOTPView` generates and stores codes in `OTPVerification` without an external SMS/email gateway (e.g., MSG91/SES) yet; wire an SMS/email provider before setting `DEMO_MODE=False`.
4. **Frontend `react-router-dom` v7 Upgrade:** Resolve the remaining `npm audit` advisory with full routing regression tests.
5. **DPDP Act 2023 & ABDM Legal/Operational Review (User to verify with advisor):**
   - Explicit granular patient **consent management** (purpose notice, consent withdrawal, data retention/deletion workflows per DPDP Act 2023).
   - ABDM ABHA/HPR/HIP integration requirements, breach-notification SOPs, and Data Processing Agreements (DPAs) with hosting, DB, and payment vendors.
6. **Database Role & Backup Verification:** Ensure production uses the dedicated least-privilege `medflow_app` role and test `pg_restore` from backups on a regular cadence.
