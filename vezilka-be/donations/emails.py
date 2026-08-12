from vezilka_data_donations.emailing import send_templated_email

OCR_COMPLETION_SUBJECT_TEMPLATE = "donations/emails/ocr_completion_subject.txt"
OCR_COMPLETION_BODY_TEMPLATE = "donations/emails/ocr_completion_body.txt"


def send_donations_email(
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


def send_ocr_completion_email(*, to_email: str, context: dict | None = None) -> int:
    return send_donations_email(
        to_email=to_email,
        subject_template=OCR_COMPLETION_SUBJECT_TEMPLATE,
        body_template=OCR_COMPLETION_BODY_TEMPLATE,
        context=context,
    )
