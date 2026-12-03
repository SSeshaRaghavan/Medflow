# MedFlow Client Demo Script & Pre-Demo Checklist (`docs/DEMO_SCRIPT.md`)

**Target Duration:** 5–7 minutes  
**Data Policy:** Synthetic demo data only (`@medflow.demo`). Never enter real patient names, phones, or live cards.

---

## 1. Synthetic Demo Accounts (Created by `python manage.py seed_demo`)

| Role | Email | Password | Demo Focus |
|---|---|---|---|
| **Patient** | `alice@medflow.demo` | `Patient@1234` | Triage search, slot booking, Razorpay test payment, PDF Rx |
| **Doctor** | `dr.sharma@medflow.demo` | `Doctor@1234` | Live queue, Vacation Mode, Rapid E-Rx builder |
| **Admin** | `admin@medflow.demo` | `Admin@1234` | Doctor verification, Workload analytics, ₹ Revenue ledger |

---

## 2. Pre-Demo Checklist (Run 10 Minutes Before Pitch)

1. **Wake the Cloud Backend & Check DB Connectivity:**
   ```powershell
   Invoke-RestMethod -Uri "https://<your-render-service>.onrender.com/health/" -TimeoutSec 60
   ```
   Confirm response is `{"status":"ok","database":"ok"}` (wakes Render free tier from sleep and verifies Supabase PostgreSQL).
2. **Verify Test Mode Banner & Keys:** Confirm `DEMO_MODE=True` and `RAZORPAY_KEY_ID` starts with `rzp_test_`.
3. **Optional Fresh Seed Reset:**
   ```powershell
   $env:DJANGO_SETTINGS_MODULE = "medflow.settings.prod"
   $env:DATABASE_URL = "<your-supabase-connection-string>"
   backend\venv\Scripts\python.exe backend/manage.py seed_demo --reset
   ```
4. **Dry-Run One Test Payment:** Confirm `/payment` displays `"DEMO MODE: test payments only"` and completes with `success@razorpay`.
5. **Open Supabase Table Editor Tab:** Keep `appointments` and `payments` tables open in a browser tab to prove live cloud persistence at the end.

---

## 3. 6-Minute Click-by-Click Walkthrough

### Minute 0:00–1:30 — Patient Triage, Allocation & Booking
1. Open the deployed HTTPS frontend URL (`https://<your-app>.vercel.app`) — point out fast load, Dark/Light theme toggle, and PWA install icon in the browser bar.
2. Click **Sign In** → click **Patient** quick-fill (`alice@medflow.demo`) → **Sign in to MedFlow**.
3. In **Book Consultation**, pick Specialty **General Physician** and type symptoms (`fever, sore throat`) → click **Find Matching Physicians**.
4. Highlight Dr. Priya Sharma (`₹500` fee, real-time wait estimate) → click **Select & Book**, pick tomorrow's date first, then choose an open time slot (`11:00 AM`). Show the *"Booking for a family member?"* toggle.
5. Click **Proceed to Checkout**.

### Minute 1:30–3:00 — Razorpay Test-Mode Payment
1. On `/payment`, highlight the **"DEMO MODE: test payments only"** banner and transparent pricing (`₹500` consultation + `₹15` platform fee = `₹515`; doctor nets `₹450` after `10%` commission).
2. Click **Pay ₹515.00 with Razorpay**.
3. In Razorpay Checkout, choose **UPI** and enter `success@razorpay` *(or Visa test card `4100 2800 0000 1007`, any future expiry/CVV, 4-digit OTP)*.
4. Show the verified confirmation screen with the server-verified `pay_...` Payment ID and `order_...` Order ID.

### Minute 3:00–4:45 — Doctor Workspace & Rapid E-Prescription
1. Sign out (note instant session + cache cleanup) and log in as **Doctor** (`dr.sharma@medflow.demo`).
2. Toggle **Vacation Pause** briefly to show instant slot freeze without deleting weekly schedules, then resume.
3. Click **Call Next Patient** on the queued patient → open **Consultation Workspace**.
4. Click a 1-click template in the **Rapid Dosage Toolbar** (e.g., `+ Paracetamol 650mg (1-0-1)`), enter Primary Diagnosis, and click **Approve & Sign Electronically**.
5. Click **Download Official PDF** to show the SHA-256 stamped digital prescription PDF.

### Minute 4:45–6:00 — Admin Revenue Portal & Live Cloud Database Proof
1. Sign out and log in as **Admin** (`admin@medflow.demo`).
2. Open **Revenue & Commissions (₹)** tab → highlight total ₹15 platform fees, 10% commission revenue, doctor net payouts, and CSV export.
3. Switch to your **Supabase Table Editor** browser tab (`payments` & `appointments` tables) and click Refresh — show the exact newly created row stored in the online PostgreSQL database in Mumbai (`ap-south-1`).

---

## 4. Offline & Bad-Network Fallbacks

### Fallback A: Local Full-Stack Docker Demo (Zero Internet Required After Build)
```powershell
# Ensure .env exists (copied from .env.example with local values)
docker compose up -d
docker compose exec backend python manage.py seed_demo
```
Open `http://localhost:8000/health/` (API) and `cd frontend; npm run start` (`http://localhost:3000`).

### Fallback B: Backup Screen Recording Checklist
Record a clean 1080p MP4 walkthrough locally before important pitches and verify:
- [ ] All 3 roles (`Patient`, `Doctor`, `Admin`) + Dark/Light toggle shown
- [ ] Razorpay Checkout test-mode flow + confirmation screen captured
- [ ] Downloaded PDF prescription opened briefly
- [ ] Supabase cloud DB refresh shown at the end
- [ ] Stored offline on desktop (e.g. `MedFlow_Backup_Demo.mp4`)
