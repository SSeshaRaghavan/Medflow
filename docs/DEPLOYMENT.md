# MedFlow Cloud Deployment Guide (`docs/DEPLOYMENT.md`)

## 1. Architecture
```text
Browser / Installed PWA
        │  HTTPS
        ▼
Vercel Static CDN  (frontend/ Vite build, VITE_API_URL -> Render URL)
        │  HTTPS REST API
        ▼
Render Web Service (backend/Dockerfile, Gunicorn + WhiteNoise, /health/)
        │
        ├──► Supabase PostgreSQL (ap-south-1 Mumbai, sslmode=require, least-privilege app role)
        ├──► Supabase Private S3 Storage (django-storages, 300s signed URLs)
        ├──► Razorpay Test Mode API (rzp_test_*, orders + verify + webhooks)
        └──► Sentry (PII scrubbed) + UptimeRobot / BetterStack monitoring /health/
```

---

## 2. Environment Variables Reference

| Variable | Where Set | Purpose |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | Render | `medflow.settings.prod` |
| `SECRET_KEY` | Render (Secret) | 50+ char random Django signing key (never `django-insecure-`) |
| `ALLOWED_HOSTS` | Render | Comma-separated backend hostnames (`medflow-api.onrender.com`) |
| `CORS_ALLOWED_ORIGINS` | Render | Exact frontend origin (`https://medflow-demo.vercel.app`, never `*`) |
| `CSRF_TRUSTED_ORIGINS` | Render | Exact frontend origin (`https://medflow-demo.vercel.app`) |
| `DATABASE_URL` | Render (Secret) | `postgres://medflow_app:<pass>@db.<ref>.supabase.co:5432/postgres?sslmode=require` |
| `DB_CONN_MAX_AGE` | Render | `600` (persistent DB connections) |
| `DB_SSL_REQUIRE` | Render | `True` |
| `USE_S3_STORAGE` | Render | `True` in cloud, `False` locally |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | Render (Secret) | Supabase Storage S3 keys |
| `AWS_STORAGE_BUCKET_NAME` | Render | Private bucket name (`medflow-private-media`) |
| `AWS_S3_ENDPOINT_URL` | Render | `https://<project-ref>.supabase.co/storage/v1/s3` |
| `AWS_S3_REGION_NAME` | Render | `ap-south-1` |
| `DEMO_MODE` | Render | `True` (refuses `rzp_live_*` keys at startup) |
| `RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET` | Render (Secret) | Razorpay Test Mode API keys (`rzp_test_...`) |
| `RAZORPAY_WEBHOOK_SECRET` | Render (Secret) | Razorpay webhook HMAC secret |
| `SENTRY_DSN` | Render (Secret) | Optional Sentry DSN (`send_default_pii=False`) |
| `VITE_API_URL` | Vercel | Full backend API URL (`https://medflow-api.onrender.com/api`) |

---

## 3. Step-by-Step Deployment

### A. Database & Storage (Supabase — Free Tier, Mumbai `ap-south-1`)
Follow `docs/BACKUP_RESTORE.md` Section 1 to create the project, least-privilege `medflow_app` role, private `medflow-private-media` bucket, run `migrate`, and run `seed_demo`.

### B. Backend Container (Render — Free Tier, Singapore)
1. Push branch (`main` after PR review) to GitHub.
2. In **Render Dashboard → New → Blueprint** (uses `render.yaml`) or **New Web Service (Docker)**:
   - Root directory: repo root (or Docker context `./backend`, Dockerfile `./backend/Dockerfile`).
   - Health Check Path: `/health/`.
   - Fill all `sync: false` environment variables from Section 2 above.
3. Verify live backend health: open `https://<your-render-service>.onrender.com/health/` → `{"status":"ok","database":"ok"}`.
4. Copy Render's **Deploy Hook URL** into GitHub Repository **Settings → Secrets and variables → Actions → `RENDER_DEPLOY_HOOK_URL`** for auto-deploys on merge to `main`.

### C. Frontend Static CDN (Vercel — Free Hobby Tier)
1. In **Vercel → Add New Project**, import `SSeshaRaghavan/Medflow`.
2. Set **Root Directory** to `frontend`.
3. Vercel automatically detects Vite (`Build Command: npm run build`, `Output Directory: dist`). `frontend/vercel.json` handles SPA rewrites and security headers.
4. Add environment variable `VITE_API_URL = https://<your-render-service>.onrender.com/api` and deploy.
5. Copy the resulting `https://<app>.vercel.app` URL back into Render's `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS`.

### D. Sentry & Uptime Monitoring
1. Create a free Sentry Django project, copy its DSN into `SENTRY_DSN` on Render. Personal data, headers, cookies, and request bodies are scrubbed in `base.py` before transmission.
2. Create a free uptime check (e.g., UptimeRobot HTTP check) targeting `https://<your-render-service>.onrender.com/health/` every 5 minutes (or trigger before demos).

---

## 4. Cold-Start Warning & Pre-Demo Wake-Up
> **Render Free Tier Limit:** Free Web Services spin down after ~15 minutes of zero inbound traffic, causing a **30–50 second cold start** on the first request. **Supabase Free Tier Limit:** Pauses databases after 7 days of inactivity. Verify current provider limits in Render & Supabase dashboards.

Before every client demo (5 minutes early):
```powershell
# Wake the Render container & verify PostgreSQL connectivity
Invoke-RestMethod -Uri "https://<your-render-service>.onrender.com/health/" -TimeoutSec 60
```
Or run the GitHub Actions **Pre-Demo Wake-Up Ping** (`keep-warm.yml`) manually via `workflow_dispatch`.

---

## 5. Rollback & Secret Rotation

### Rollback
- **Frontend (Vercel):** Deployments → select last healthy deployment → **Instant Rollback**.
- **Backend (Render):** Events / Deploys → select last known-good build → **Rollback to this deploy** (or `git revert <commit>` on `main` and push).
- **Database:** Restore pre-deploy `pg_dump` snapshot per `docs/BACKUP_RESTORE.md`.

### Secret Rotation
1. **Django `SECRET_KEY`:** Generate a new 50+ char key, update `SECRET_KEY` on Render, redeploy (invalidates active sessions/password-reset links; users simply log back in).
2. **Database Password:** Update `ALTER ROLE medflow_app WITH PASSWORD '<new>';` in Supabase SQL Editor, immediately update `DATABASE_URL` on Render, redeploy.
3. **Razorpay / S3 Keys:** Generate replacement keys in Razorpay / Supabase Dashboard, update Render env vars, redeploy, then revoke old keys.
