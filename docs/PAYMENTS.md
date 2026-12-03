# MedFlow Payments Guide (Razorpay Test Mode Only)

## Architecture & Security Guarantees
* **Server-Side Amount Calculation:** `/api/payments/orders/` calculates `amount_paise = (consultation_fee + ₹15 platform_fee) × 100` directly from PostgreSQL (`DoctorProfile` / `Appointment`). Any client-supplied amount is ignored.
* **Integer Paise:** `Payment.amount_paise` stores integer paise (`₹515.00` → `51500`) to eliminate floating-point rounding drift.
* **Signature Verification & Webhooks:**
  * `/api/payments/verify/` verifies `razorpay_order_id|razorpay_payment_id` with `razorpay.Client.utility.verify_payment_signature(...)` (idempotent).
  * `/api/payments/webhook/` verifies `X-Razorpay-Signature` against the raw HTTP request body with `verify_webhook_signature(...)`, handles duplicate deliveries safely, and scrubs card/UPI/PII keys before storing `raw_event`.
* **Live-Key Guard:** `medflow.settings.prod` refuses to start if `rzp_live_*` is set while `DEMO_MODE=True` (or if `rzp_test_*` is set while `DEMO_MODE=False`).

---

## Official Razorpay Test Mode Credentials (Zero Real Money)
Source: Razorpay Test Mode Documentation (ensure `RAZORPAY_KEY_ID` starts with `rzp_test_` in your backend environment):

* **Test UPI Handles:**
  * **Success:** `success@razorpay`
  * **Failure:** `failure@razorpay`
* **Test Cards** *(any future expiry date, any 3-digit CVV)*:
  * **Visa Debit:** `4100 2800 0000 1007`
  * **Mastercard Credit:** `5555 5100 0008 1006`
  * **Card OTP on mock bank screen:** Enter any **4–10 digits** for **Success**, or fewer than 4 digits for **Failure**.

---

## Client Demo Click Path
1. Log in as the synthetic patient (`alice@medflow.demo` / `Patient@1234`).
2. Search for a doctor (e.g., Dr. Priya Sharma, `₹500` fee + `₹15` platform fee = `₹515`), select a date & time slot, and click **Book & Proceed to Payment**.
3. On `/payment`, confirm the **"DEMO MODE: test payments only"** banner is visible and the transparent breakdown shows Consultation Fee (`₹500`), Platform Convenience Fee (`₹15`), Doctor Net Share (`90%`), and Total Payable (`₹515`).
4. Click **Pay ₹515 with Razorpay (Test Mode)**, select **UPI** (`success@razorpay`) or **Card** (`4100 2800 0000 1007`), and authorize.
5. Verify the confirmation screen displays the Razorpay `pay_...` Payment ID and `order_...` Order ID, and check the Appointment / Admin Revenue Ledger (`GET /api/appointments/admin-revenue/`) to confirm it persisted in the online database.
