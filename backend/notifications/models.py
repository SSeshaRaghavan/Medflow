from django.db import models
from accounts.models import User
import uuid


class Notification(models.Model):
    class NotificationType(models.TextChoices):
        QUEUE_UPDATE = 'queue_update', 'Queue Update'
        BOOKING_CREATED = 'booking_created', 'Booking Created'
        BOOKING_CANCELLED = 'booking_cancelled', 'Booking Cancelled'
        BOOKING_RESCHEDULED = 'booking_rescheduled', 'Booking Rescheduled'
        CONSULTATION_CALLED = 'consultation_called', 'Consultation Called'
        PRESCRIPTION_ISSUED = 'prescription_issued', 'Prescription Issued'
        CAPACITY_ALERT = 'capacity_alert', 'Capacity Alert'
        SYSTEM = 'system', 'System Notice'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    booking = models.ForeignKey(
        'appointments.Appointment',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    notification_type = models.CharField(
        max_length=30, choices=NotificationType.choices, default=NotificationType.SYSTEM
    )
    is_read = models.BooleanField(default=False)
    link = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'notifications'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read', '-created_at'], name='notif_recip_read_idx'),
        ]

    def __str__(self):
        return f'{self.title} -> {self.recipient.email}'


class PushSubscription(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='push_subscriptions')
    endpoint = models.URLField(max_length=500, unique=True)
    p256dh_key = models.CharField(max_length=255)
    auth_key = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'push_subscriptions'
        ordering = ['-created_at']

    def __str__(self):
        return f'PushSub({self.user.email})'

