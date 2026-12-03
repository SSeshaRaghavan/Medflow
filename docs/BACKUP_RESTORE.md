# MedFlow Cloud PostgreSQL, S3 Storage & Backup/Restore Guide

## 1. Provisioning Managed PostgreSQL & Storage (Supabase — Mumbai `ap-south-1`)

> **Important:** MedFlow's free demo setup uses **Supabase** (Free tier supports `ap-south-1` Mumbai and bundles S3-compatible private bucket storage without requiring a credit card up front). Note that Supabase Free projects pause after 7 days of inactivity and **do not include automated daily platform backups** (daily backups & Point-in-Time Recovery require Supabase Pro — verify current limits at https://supabase.com/pricing before launch). Use the `pg_dump` procedure below before every demo and launch milestone.

### Step-by-Step Setup
1. **Create Supabase Project:** Select region **South Asia (Mumbai — `ap-south-1`)** and generate a strong database password.
2. **Create Dedicated Least-Privilege App Role (never run Django as `postgres`):**
   In the Supabase SQL Editor, run:
   ```sql
   CREATE ROLE medflow_app WITH LOGIN PASSWORD '<strong-unique-app-password>';
   GRANT CONNECT ON DATABASE postgres TO medflow_app;
   GRANT USAGE, CREATE ON SCHEMA public TO medflow_app;
   ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO medflow_app;
   ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO medflow_app;
   ```
3. **Construct `DATABASE_URL` with SSL enforced:**
   ```text
   postgres://medflow_app:<url-encoded-password>@db.<project-ref>.supabase.co:5432/postgres?sslmode=require
   ```
4. **Run Migrations & Synthetic Seed Against Cloud DB (from local PowerShell):**
   ```powershell
   $env:DJANGO_SETTINGS_MODULE = "medflow.settings.prod"
   $env:DATABASE_URL = "postgres://medflow_app:<password>@db.<project-ref>.supabase.co:5432/postgres?sslmode=require"
   backend\venv\Scripts\python.exe backend/manage.py migrate
   backend\venv\Scripts\python.exe backend/manage.py seed_demo
   ```
5. **Private S3-Compatible Object Storage (Supabase Storage):**
   - In Supabase Dashboard → **Storage**, create a **private** bucket named `medflow-private-media` (keep **Public bucket** UNCHECKED).
   - Under Storage Settings → **S3 Access Keys**, generate an Access Key ID and Secret Access Key.
   - Set `USE_S3_STORAGE=True`, `AWS_STORAGE_BUCKET_NAME=medflow-private-media`, `AWS_S3_ENDPOINT_URL=https://<project-ref>.supabase.co/storage/v1/s3`, `AWS_S3_REGION_NAME=ap-south-1`, `AWS_ACCESS_KEY_ID`, and `AWS_SECRET_ACCESS_KEY` in your backend environment.
   - MedFlow generates short-lived (300-second) signed URLs (`AWS_QUERYSTRING_AUTH=True`, `AWS_DEFAULT_ACL=None`).

---

## 2. Backup & Tested Restore Procedure

### Manual / Scheduled Logical Backup (`pg_dump`)
Run before any schema migration or live client demo:
```powershell
pg_dump "postgres://postgres:<admin-password>@db.<project-ref>.supabase.co:5432/postgres?sslmode=require" `
  --format=custom --no-owner --no-privileges -f "medflow_backup_$(Get-Date -Format 'yyyyMMdd_HHmm').dump"
```

### Restore Procedure (`pg_restore`)
Verify regularly against a staging database or fresh local PostgreSQL container (`docker compose up -d db`):
```powershell
# 1. Start clean local verification DB (or target staging DB)
pg_restore --clean --if-exists --no-owner --no-privileges `
  -d "postgres://medflow_user:<password>@localhost:5432/medflow_db" `
  .\medflow_backup_YYYYMMDD_HHMM.dump

# 2. Verify row counts and health endpoint
backend\venv\Scripts\python.exe backend/manage.py check
```
### Automated Platform Backups (When Upgrading to Paid Tier)
- **Supabase Pro / Render Managed Postgres / RDS:** Enable automated daily snapshots + Point-in-Time Recovery (PITR) with encrypted volumes at rest and 7–30 day retention. Always run a quarterly restore test into a staging database to verify snapshot integrity.
