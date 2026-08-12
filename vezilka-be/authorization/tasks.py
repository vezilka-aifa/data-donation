"""Celery tasks for authorization-related transactional emails.

Tasks auto-retry on transient transport failures (rate-limit, server error).
They do not retry on validation/auth errors - those indicate a bug or
misconfig and should fail fast and loudly.
"""

from urllib.parse import urlencode

from celery import shared_task
from django.conf import settings
from django.core import signing
from django.urls import reverse

from vezilka_data_donations.email import TRANSIENT_EMAIL_ERRORS

from .emails import send_authorization_email, send_welcome_with_cancel_email


# Salt namespace for cancel-claim tokens. Changing it invalidates all
# outstanding cancel links at once - useful for an incident-response break-glass
# rotation; otherwise leave alone.
CANCEL_CLAIM_SIGNING_SALT = "authorization.cancel-claim.v1"

# 90 days. Long enough that an on-vacation legitimate owner can still act, short
# enough that we're not committing to indefinite link validity.
CANCEL_CLAIM_TTL_SECONDS = 90 * 24 * 60 * 60


def build_cancel_claim_token(user_id, email_at_send: str) -> str:
    """Mint a signed JWT-like token for the cancel-claim link.

    Uses ``django.core.signing`` rather than a separate JWT library - same
    HMAC primitive, signed with ``SECRET_KEY``, serialised + timestamped
    for us. The cancel-claim view calls ``signing.loads(..., max_age=...)``
    to validate.

    Payload is intentionally minimal: just user_id and email_at_send.
    The view re-fetches the user and checks email_at_send still matches -
    the stale-link guard described in the plan.
    """
    return signing.dumps(
        {"user_id": str(user_id), "email_at_send": email_at_send},
        salt=CANCEL_CLAIM_SIGNING_SALT,
    )


def build_cancel_claim_url(user_id, email_at_send: str) -> str:
    """Build the absolute cancel-claim URL embedded in welcome emails."""
    token = build_cancel_claim_token(user_id, email_at_send)
    public_base = (
        getattr(settings, "PUBLIC_BASE_URL", "") or ""
    ).rstrip("/")
    if not public_base:
        # Fall back to the cancel-claim path on the assumption the email
        # client will resolve it against the user's local origin. In
        # production PUBLIC_BASE_URL is set; this path is for dev parity.
        public_base = ""
    # Use a named URL so future renames stay in sync. The view is mounted
    # in PR4's urls.py.
    path = reverse("email-cancel-claim")
    qs = urlencode({"token": token})
    return f"{public_base}{path}?{qs}"


@shared_task(
    autoretry_for=TRANSIENT_EMAIL_ERRORS,
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=3,
)
def send_welcome_with_cancel_email_task(
    to_email: str,
    user_id: str,
    email_at_send: str,
    first_name: str = "",
) -> str:
    cancel_url = build_cancel_claim_url(user_id, email_at_send)
    return send_welcome_with_cancel_email(
        to_email=to_email,
        context={
            "first_name": first_name,
            "cancel_url": cancel_url,
        },
    )


@shared_task(
    autoretry_for=TRANSIENT_EMAIL_ERRORS,
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=3,
)
def send_authorization_email_task(
    to_email: str,
    subject_template: str,
    body_template: str,
    context: dict | None = None,
) -> str:
    return send_authorization_email(
        to_email=to_email,
        subject_template=subject_template,
        body_template=body_template,
        context=context,
    )


@shared_task(
    autoretry_for=TRANSIENT_EMAIL_ERRORS,
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=3,
)
def send_email_confirmation_task(
    to_email: str,
    confirm_url: str,
    first_name: str = "",
) -> str:
    return send_authorization_email(
        to_email=to_email,
        subject_template="authorization/emails/confirm_email_subject.txt",
        body_template="authorization/emails/confirm_email_body.txt",
        context={
            "first_name": first_name,
            "confirm_url": confirm_url,
        },
    )
