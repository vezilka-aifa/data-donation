import logging

from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from audit import helpers as audit
from authorization.recaptcha import RecaptchaRequired

from .choices import ContactStatus
from .models import ContactMessage
from .serializers import ContactMessageSerializer
from .tasks import send_contact_notification_email_task
from .throttles import ContactMessageThrottle

logger = logging.getLogger(__name__)


class ContactMessageCreateView(generics.CreateAPIView):
    """Public endpoint for inbound contact + bug-report submissions.

    Anonymous (no auth required). IP-throttled. Honeypot-protected.

    On a tripped honeypot, returns a synthetic 201 with empty payload so
    spam bots can't distinguish detection from success.
    """

    queryset = ContactMessage.objects.all()
    serializer_class = ContactMessageSerializer
    permission_classes = [AllowAny, RecaptchaRequired]
    throttle_classes = [ContactMessageThrottle]

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx.setdefault("honeypot_tripped", False)
        return ctx

    def create(self, request, *args, **kwargs):
        # Check honeypot BEFORE running serializer validation. A bot whose
        # other fields are also invalid would otherwise get a 400, which
        # leaks the fact that we noticed. Bail to a synthetic 201 instead.
        honeypot_raw = str(request.data.get("website", "") or "").strip()
        if honeypot_raw:
            # #125 - read the IP through `audit._client_ip` instead of a
            # local helper that trusted left-most XFF blindly. The audit
            # helper prefers `X-Real-IP` (set by our own nginx) before
            # falling back to XFF, so the log records the nginx-stamped
            # value rather than an attacker-supplied header value an
            # incident-responder might grep into.
            logger.info(
                "Contact honeypot tripped from %s (silently dropped)",
                audit._client_ip(request) or "unknown",
            )
            return Response(
                {"id": None, "created_at": None},
                status=status.HTTP_201_CREATED,
            )

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        instance = self.perform_create(serializer)
        out = ContactMessageSerializer(instance, context=self.get_serializer_context()).data
        # Honeypot field is write_only; ensure it doesn't leak in the response.
        out.pop("website", None)
        return Response(out, status=status.HTTP_201_CREATED)

    def perform_create(self, serializer):
        user = self.request.user if self.request.user.is_authenticated else None
        instance = serializer.save(actor=user, status=ContactStatus.NEW)

        audit.log(
            "contact.message.created",
            target=instance,
            request=self.request,
            metadata={
                "email": instance.email,
                "source": instance.source,
                "page_url": instance.page_url or "",
            },
        )

        try:
            send_contact_notification_email_task.delay(str(instance.id))
        except Exception:
            # Celery broker down should not block the user's submission;
            # the message is already persisted and visible in admin.
            logger.exception(
                "Failed to queue contact-notification email for %s",
                instance.id,
            )

        return instance
