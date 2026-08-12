"""Thin wrapper around `send_templated_email` for contact notifications.

Templates live under `contact/templates/contact/emails/`; the function
takes a context dict produced by `contact.tasks` and dispatches via the
project's Resend transport (which falls through to the Django console
backend when `RESEND_API_KEY` is empty - see settings.py).
"""

from vezilka_data_donations.emailing import send_templated_email

from .choices import ContactSource


# Default subject/body used for the contact form + bug reports.
SUBJECT_TEMPLATE = "contact/emails/new_message_subject.txt"
BODY_TEMPLATE = "contact/emails/new_message_body.txt"

# Per-source overrides. A source not listed here falls back to the default
# pair above, so an unmapped/new source can never break the notification.
TEMPLATES_BY_SOURCE = {
    ContactSource.PARTNER_SUPPORT: {
        "subject": "contact/emails/partner_support_subject.txt",
        "body": "contact/emails/partner_support_body.txt",
    },
}


def send_contact_notification_email(
    *,
    to_email: str,
    context: dict,
    reply_to: str,
    idempotency_key: str,
) -> str:
    source = context.get("source", ContactSource.CONTACT_FORM)
    templates = TEMPLATES_BY_SOURCE.get(
        source, {"subject": SUBJECT_TEMPLATE, "body": BODY_TEMPLATE}
    )
    tags = [
        {"name": "category", "value": "contact"},
        {"name": "source", "value": str(source)},
    ]
    return send_templated_email(
        to_email=to_email,
        subject_template=templates["subject"],
        body_template=templates["body"],
        context=context,
        reply_to=reply_to,
        tags=tags,
        idempotency_key=idempotency_key,
    )
