import json
import logging
from django.conf import settings
from .models import Notification, PushSubscription

logger = logging.getLogger(__name__)


def send_web_push(user, title, body, url=''):
    vapid_private_key = getattr(settings, 'VAPID_PRIVATE_KEY', '')
    vapid_claim_email = getattr(settings, 'VAPID_CLAIM_EMAIL', 'mailto:admin@medflow.demo')
    if not vapid_private_key:
        return
    try:
        from pywebpush import webpush, WebPushException
    except ImportError:
        return

    subs = PushSubscription.objects.filter(user=user)
    payload = json.dumps({'title': title, 'body': body, 'url': url or '/'})
    for sub in subs:
        try:
            webpush(
                subscription_info={
                    'endpoint': sub.endpoint,
                    'keys': {
                        'p256dh': sub.p256dh_key,
                        'auth': sub.auth_key,
                    },
                },
                data=payload,
                vapid_private_key=vapid_private_key,
                vapid_claims={'sub': vapid_claim_email},
            )
        except WebPushException as exc:
            if getattr(exc, 'response', None) and exc.response.status_code in (404, 410):
                sub.delete()
            else:
                logger.warning('Web push delivery failed: %s', exc)


def create_notification(
    recipient,
    title,
    message,
    notification_type=Notification.NotificationType.SYSTEM,
    link='',
    booking=None,
):
    notif = Notification.objects.create(
        recipient=recipient,
        booking=booking,
        title=title,
        message=message,
        notification_type=notification_type,
        link=link,
    )
    send_web_push(recipient, title, message, url=link)
    return notif
