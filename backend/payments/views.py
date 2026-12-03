from decimal import Decimal
import json
import logging
import razorpay
from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.models import User, DoctorProfile
from appointments.models import Appointment
from .models import Payment

logger = logging.getLogger(__name__)

PLATFORM_FEE_INR = Decimal('15.00')
SCRUB_KEYS = {'card', 'vpa', 'email', 'contact', 'notes', 'acquirer_data', 'upi', 'bank', 'wallet'}


def _get_razorpay_client():
    key_id = getattr(settings, 'RAZORPAY_KEY_ID', '')
    key_secret = getattr(settings, 'RAZORPAY_KEY_SECRET', '')
    if not key_id or not key_secret:
        return None, None
    return razorpay.Client(auth=(key_id, key_secret)), key_id


def _scrub_event_payload(payload):
    if not isinstance(payload, dict):
        return {}
    cleaned = {}
    for k, v in payload.items():
        if k.lower() in SCRUB_KEYS:
            continue
        if isinstance(v, dict):
            cleaned[k] = _scrub_event_payload(v)
        else:
            cleaned[k] = v
    return cleaned


def _compute_server_amount_paise(appointment=None, doctor_id=None):
    fee = Decimal('500.00')
    if appointment is not None:
        fee = Decimal(str(appointment.consultation_fee))
    elif doctor_id:
        doc = User.objects.select_related('doctor_profile').filter(
            id=doctor_id, role=User.Role.DOCTOR, is_active=True
        ).first()
        if not doc:
            return None
        prof = getattr(doc, 'doctor_profile', None)
        if prof and prof.consultation_fee:
            fee = Decimal(str(prof.consultation_fee))
    total_inr = fee + PLATFORM_FEE_INR
    return int((total_inr * 100).to_integral_value())


class CreateOrderView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        client, key_id = _get_razorpay_client()
        if client is None:
            return Response(
                {'error': 'Razorpay test keys are not configured on the server.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        appointment_id = request.data.get('appointment_id')
        doctor_id = request.data.get('doctor_id')
        appointment = None

        if appointment_id:
            appointment = get_object_or_404(Appointment, pk=appointment_id)
            if appointment.patient != request.user:
                return Response(
                    {'error': 'You cannot initiate payment for another patient appointment.'},
                    status=status.HTTP_403_FORBIDDEN,
                )

        amount_paise = _compute_server_amount_paise(appointment=appointment, doctor_id=doctor_id)
        if amount_paise is None or amount_paise <= 0:
            return Response({'error': 'Invalid consultation target.'}, status=status.HTTP_400_BAD_REQUEST)

        receipt = f'mf_{str(appointment.id)[:16] if appointment else str(request.user.id)[:16]}'
        order_data = {
            'amount': amount_paise,
            'currency': 'INR',
            'receipt': receipt[:40],
            'payment_capture': 1,
        }
        order = client.order.create(data=order_data)

        payment = Payment.objects.create(
            user=request.user,
            appointment=appointment,
            amount_paise=amount_paise,
            currency='INR',
            razorpay_order_id=order['id'],
            status=Payment.Status.CREATED,
            raw_event={'order_status': order.get('status', 'created')},
        )

        return Response(
            {
                'payment_id': str(payment.id),
                'order_id': payment.razorpay_order_id,
                'amount_paise': payment.amount_paise,
                'currency': payment.currency,
                'key_id': key_id,
                'demo_mode': bool(getattr(settings, 'DEMO_MODE', True)),
            },
            status=status.HTTP_201_CREATED,
        )


class VerifyPaymentView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        client, _ = _get_razorpay_client()
        if client is None:
            return Response(
                {'error': 'Razorpay test keys are not configured on the server.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        order_id = (request.data.get('razorpay_order_id') or '').strip()
        payment_id = (request.data.get('razorpay_payment_id') or '').strip()
        signature = (request.data.get('razorpay_signature') or '').strip()

        if not order_id or not payment_id or not signature:
            return Response(
                {'error': 'razorpay_order_id, razorpay_payment_id, and razorpay_signature are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        payment = get_object_or_404(Payment.objects.select_for_update(), razorpay_order_id=order_id)
        if payment.user != request.user:
            return Response({'error': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)

        if payment.status == Payment.Status.PAID and payment.razorpay_payment_id == payment_id:
            return Response(
                {
                    'status': 'paid',
                    'order_id': payment.razorpay_order_id,
                    'razorpay_payment_id': payment.razorpay_payment_id,
                    'amount_paise': payment.amount_paise,
                    'idempotent': True,
                },
                status=status.HTTP_200_OK,
            )

        try:
            client.utility.verify_payment_signature({
                'razorpay_order_id': order_id,
                'razorpay_payment_id': payment_id,
                'razorpay_signature': signature,
            })
        except razorpay.errors.SignatureVerificationError:
            if payment.status != Payment.Status.PAID:
                payment.status = Payment.Status.FAILED
                payment.save(update_fields=['status', 'updated_at'])
            logger.warning('Payment signature verification failed for order %s', order_id)
            return Response({'error': 'Invalid payment signature.'}, status=status.HTTP_400_BAD_REQUEST)

        payment.status = Payment.Status.PAID
        payment.razorpay_payment_id = payment_id
        payment.save(update_fields=['status', 'razorpay_payment_id', 'updated_at'])

        if payment.appointment:
            appt = Appointment.objects.select_for_update().get(pk=payment.appointment_id)
            appt.payment_status = 'paid'
            appt.payment_id = payment_id
            appt.save(update_fields=['payment_status', 'payment_id', 'updated_at'])

        return Response(
            {
                'status': 'paid',
                'order_id': payment.razorpay_order_id,
                'razorpay_payment_id': payment.razorpay_payment_id,
                'amount_paise': payment.amount_paise,
                'idempotent': False,
            },
            status=status.HTTP_200_OK,
        )


class RazorpayWebhookView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @transaction.atomic
    def post(self, request):
        webhook_secret = getattr(settings, 'RAZORPAY_WEBHOOK_SECRET', '')
        signature = request.headers.get('X-Razorpay-Signature', '')
        if not webhook_secret or not signature:
            return Response({'error': 'Webhook signature missing or secret unconfigured.'}, status=status.HTTP_400_BAD_REQUEST)

        raw_body = request.body.decode('utf-8')
        client = razorpay.Client(auth=(
            getattr(settings, 'RAZORPAY_KEY_ID', '') or 'webhook',
            getattr(settings, 'RAZORPAY_KEY_SECRET', '') or 'webhook',
        ))

        try:
            client.utility.verify_webhook_signature(raw_body, signature, webhook_secret)
        except razorpay.errors.SignatureVerificationError:
            logger.warning('Rejected Razorpay webhook due to invalid signature.')
            return Response({'error': 'Invalid webhook signature.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            payload = json.loads(raw_body)
        except json.JSONDecodeError:
            return Response({'error': 'Invalid JSON payload.'}, status=status.HTTP_400_BAD_REQUEST)

        event = payload.get('event', '')
        entity = payload.get('payload', {}).get('payment', {}).get('entity', {})
        order_id = entity.get('order_id') or payload.get('payload', {}).get('order', {}).get('entity', {}).get('id')
        rzp_payment_id = entity.get('id')

        if not order_id:
            return Response({'status': 'ignored'}, status=status.HTTP_200_OK)

        payment = Payment.objects.select_for_update().filter(razorpay_order_id=order_id).first()
        if not payment:
            return Response({'status': 'order_not_found'}, status=status.HTTP_200_OK)

        if payment.status == Payment.Status.PAID and event in ('payment.captured', 'order.paid'):
            return Response({'status': 'already_processed'}, status=status.HTTP_200_OK)

        scrubbed = _scrub_event_payload({'event': event, 'status': entity.get('status'), 'method': entity.get('method')})
        if event in ('payment.captured', 'order.paid'):
            payment.status = Payment.Status.PAID
            if rzp_payment_id:
                payment.razorpay_payment_id = rzp_payment_id
            if payment.appointment_id:
                Appointment.objects.filter(pk=payment.appointment_id).update(
                    payment_status='paid',
                    payment_id=rzp_payment_id or payment.razorpay_order_id,
                )
        elif event == 'payment.failed' and payment.status != Payment.Status.PAID:
            payment.status = Payment.Status.FAILED
        elif event.startswith('refund.'):
            payment.status = Payment.Status.REFUNDED

        payment.raw_event = scrubbed
        payment.save(update_fields=['status', 'razorpay_payment_id', 'raw_event', 'updated_at'])
        return Response({'status': 'processed'}, status=status.HTTP_200_OK)
