import logging

from celery import shared_task
from django.conf import settings

from vezilka_data_donations.email import TRANSIENT_EMAIL_ERRORS

from .choices import ContactSource
from .emails import send_contact_notification_email
from .models import ContactMessage


logger = logging.getLogger(__name__)


@shared_task(
    autoretry_for=TRANSIENT_EMAIL_ERRORS,
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=3,
)
def send_contact_notification_email_task(contact_msg_id: str):
    """Notify the admin mailbox of a new contact submission.

    Transient transport failures auto-retry with backoff. Permanent failures
    (4xx, programming errors) bubble up so they fail loudly. A retry can
    in principle deliver the notification twice - the Graph transport has
    no idempotency primitive - but the volume is low enough that the
    operational cost is negligible compared to losing the notification.
    """
    try:
        msg = ContactMessage.objects.select_related("actor").get(
            pk=contact_msg_id
        )
    except ContactMessage.DoesNotExist:
        logger.info(
            "Contact message %s vanished before notification could send",
            contact_msg_id,
        )
        return

    source_label = ContactSource(msg.source).label
    context = {
        "name": msg.name,
        "email": msg.email,
        "message": msg.message,
        "source": msg.source,
        "source_label": str(source_label),
        "page_url": msg.page_url,
        "created_at": msg.created_at.isoformat(timespec="seconds"),
        "actor_email": msg.actor.email if msg.actor else None,
    }

    send_contact_notification_email(
        to_email=settings.CONTACT_NOTIFY_EMAIL,
        context=context,
        reply_to=msg.email,
        idempotency_key=f"contact:{msg.id}",
    )
