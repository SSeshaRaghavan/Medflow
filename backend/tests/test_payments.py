import hashlib
import hmac
import json
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from accounts.models import User, DoctorProfile, PatientProfile
from appointments.models import Appointment
from payments.models import Payment


TEST_KEY_ID = 'rzp_test_medflowdemo123'
TEST_KEY_SECRET = 'test_secret_medflow_123456'
TEST_WEBHOOK_SECRET = 'whsec_test_medflow_654321'


@override_settings(
    DEMO_MODE=True,
    RAZORPAY_KEY_ID=TEST_KEY_ID,
    RAZORPAY_KEY_SECRET=TEST_KEY_SECRET,
    RAZORPAY_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET,
)
class RazorpayPaymentsTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.patient = User.objects.create_user(
            email='pay_pat@medflow.demo',
            password='Password@123',
            first_name='Pay',
            last_name='Patient',
            role=User.Role.PATIENT,
        )
        PatientProfile.objects.create(user=self.patient)

        self.other_patient = User.objects.create_user(
            email='pay_other@medflow.demo',
            password='Password@123',
            first_name='Other',
            last_name='Patient',
            role=User.Role.PATIENT,
        )
        PatientProfile.objects.create(user=self.other_patient)

        self.doctor = User.objects.create_user(
            email='pay_doc@medflow.demo',
            password='Password@123',
            first_name='Pay',
            last_name='Doctor',
            role=User.Role.DOCTOR,
        )
        DoctorProfile.objects.create(
            user=self.doctor,
            license_number='PAY-MCI-001',
            specialty='Cardiology',
            consultation_fee=600.00,
            is_verified=True,
        )

        self.appointment = Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            queue_number=1,
            scheduled_date=timezone.localdate(),
            chief_complaint='Chest checkup',
            consultation_fee=600.00,
            platform_fee=15.00,
            payment_status='pending',
        )

    @patch('razorpay.resources.Order.create')
    def test_order_creation_ignores_client_amount_tampering(self, mock_order_create):
        mock_order_create.return_value = {'id': 'order_test_001', 'status': 'created'}
        self.client.force_authenticate(user=self.patient)

        # Client attempts to tamper amount_paise down to 100 (₹1)
        res = self.client.post(
            '/api/payments/orders/',
            {
                'appointment_id': str(self.appointment.id),
                'amount_paise': 100,
                'amount': 1,
            },
            format='json',
        )
        self.assertEqual(res.status_code, 201)
        # Server computes (600 + 15) * 100 = 61500 paise from DB
        self.assertEqual(res.data['amount_paise'], 61500)
        self.assertEqual(res.data['order_id'], 'order_test_001')
        self.assertEqual(res.data['key_id'], TEST_KEY_ID)
        self.assertNotIn('key_secret', res.data)

        # Confirm Razorpay SDK received server-side 61500 paise
        called_payload = mock_order_create.call_args[1]['data']
        self.assertEqual(called_payload['amount'], 61500)

        payment = Payment.objects.get(razorpay_order_id='order_test_001')
        self.assertEqual(payment.amount_paise, 61500)
        self.assertEqual(payment.status, Payment.Status.CREATED)

    def test_other_patient_cannot_create_order_for_foreign_appointment(self):
        self.client.force_authenticate(user=self.other_patient)
        res = self.client.post(
            '/api/payments/orders/',
            {'appointment_id': str(self.appointment.id)},
            format='json',
        )
        self.assertEqual(res.status_code, 403)

    def test_verify_valid_signature_and_idempotency(self):
        Payment.objects.create(
            user=self.patient,
            appointment=self.appointment,
            amount_paise=61500,
            razorpay_order_id='order_verify_001',
            status=Payment.Status.CREATED,
        )
        pay_id = 'pay_test_001'
        sig = hmac.new(
            TEST_KEY_SECRET.encode('utf-8'),
            f'order_verify_001|{pay_id}'.encode('utf-8'),
            hashlib.sha256,
        ).hexdigest()

        self.client.force_authenticate(user=self.patient)
        res = self.client.post(
            '/api/payments/verify/',
            {
                'razorpay_order_id': 'order_verify_001',
                'razorpay_payment_id': pay_id,
                'razorpay_signature': sig,
            },
            format='json',
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['status'], 'paid')
        self.assertFalse(res.data['idempotent'])

        self.appointment.refresh_from_db()
        self.assertEqual(self.appointment.payment_status, 'paid')
        self.assertEqual(self.appointment.payment_id, pay_id)

        # Second identical verification must be idempotent
        res2 = self.client.post(
            '/api/payments/verify/',
            {
                'razorpay_order_id': 'order_verify_001',
                'razorpay_payment_id': pay_id,
                'razorpay_signature': sig,
            },
            format='json',
        )
        self.assertEqual(res2.status_code, 200)
        self.assertTrue(res2.data['idempotent'])

    def test_tampered_signature_is_rejected(self):
        payment = Payment.objects.create(
            user=self.patient,
            appointment=self.appointment,
            amount_paise=61500,
            razorpay_order_id='order_tamper_001',
            status=Payment.Status.CREATED,
        )
        self.client.force_authenticate(user=self.patient)
        res = self.client.post(
            '/api/payments/verify/',
            {
                'razorpay_order_id': 'order_tamper_001',
                'razorpay_payment_id': 'pay_fake_999',
                'razorpay_signature': 'tampered_signature_hex',
            },
            format='json',
        )
        self.assertEqual(res.status_code, 400)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.FAILED)
        self.appointment.refresh_from_db()
        self.assertEqual(self.appointment.payment_status, 'pending')

    def test_webhook_valid_duplicate_and_tampered(self):
        payment = Payment.objects.create(
            user=self.patient,
            appointment=self.appointment,
            amount_paise=61500,
            razorpay_order_id='order_wh_001',
            status=Payment.Status.CREATED,
        )
        body = json.dumps({
            'event': 'payment.captured',
            'payload': {
                'payment': {
                    'entity': {
                        'id': 'pay_wh_001',
                        'order_id': 'order_wh_001',
                        'status': 'captured',
                        'method': 'upi',
                        'vpa': 'success@razorpay',
                    }
                }
            },
        })
        bad_res = self.client.post(
            '/api/payments/webhook/',
            data=body,
            content_type='application/json',
            HTTP_X_RAZORPAY_SIGNATURE='wrong_sig',
        )
        self.assertEqual(bad_res.status_code, 400)

        valid_sig = hmac.new(
            TEST_WEBHOOK_SECRET.encode('utf-8'),
            body.encode('utf-8'),
            hashlib.sha256,
        ).hexdigest()
        ok_res = self.client.post(
            '/api/payments/webhook/',
            data=body,
            content_type='application/json',
            HTTP_X_RAZORPAY_SIGNATURE=valid_sig,
        )
        self.assertEqual(ok_res.status_code, 200)
        self.assertEqual(ok_res.data['status'], 'processed')

        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PAID)
        self.assertNotIn('vpa', payment.raw_event)

        # Duplicate webhook delivery must be handled safely
        dup_res = self.client.post(
            '/api/payments/webhook/',
            data=body,
            content_type='application/json',
            HTTP_X_RAZORPAY_SIGNATURE=valid_sig,
        )
        self.assertEqual(dup_res.status_code, 200)
        self.assertEqual(dup_res.data['status'], 'already_processed')
