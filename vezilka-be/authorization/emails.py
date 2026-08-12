from vezilka_data_donations.emailing import send_templated_email


WELCOME_WITH_CANCEL_SUBJECT_TEMPLATE = (
    "authorization/emails/welcome_with_cancel_subject.txt"
)
WELCOME_WITH_CANCEL_BODY_TEMPLATE = (
    "authorization/emails/welcome_with_cancel_body.txt"
)


def send_authorization_email(
    *,
    to_email: str,
    subject_template: str,
    body_template: str,
    context: dict | None = None,
) -> int:
    return send_templated_email(
        to_email=to_email,
        subject_template=subject_template,
        body_template=body_template,
        context=context,
    )


def send_welcome_with_cancel_email(
    *, to_email: str, context: dict | None = None
) -> int:
    """Dispatch the welcome + 'this isn't me' email.

    ``context`` must include ``cancel_url`` (signed link to the
    cancel-claim view) and optionally ``first_name``.
    """
    return send_authorization_email(
        to_email=to_email,
        subject_template=WELCOME_WITH_CANCEL_SUBJECT_TEMPLATE,
        body_template=WELCOME_WITH_CANCEL_BODY_TEMPLATE,
        context=context,
    )
