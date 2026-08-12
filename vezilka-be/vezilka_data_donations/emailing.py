"""Render Django templates and dispatch via the project email transport.

Templates are loaded by base name. For a base ``foo``, this looks up:

* ``foo_subject.txt``  - required, rendered to a single-line subject.
* ``foo_body.txt``     - required, plain-text body.
* ``foo_body.html``    - optional, HTML body. If absent, the plain-text body
                         is wrapped in a minimal ``<pre>`` so the transport
                         always receives an HTML part.

Existing call sites pass full template paths via ``subject_template`` /
``body_template`` for backwards compatibility; in that mode the HTML
template is inferred by replacing the body's ``.txt`` suffix with ``.html``.
"""

from __future__ import annotations

from django.template import TemplateDoesNotExist
from django.template.loader import render_to_string

from vezilka_data_donations.email import send_email


def _render_subject(subject_template: str, context: dict | None = None) -> str:
    rendered = render_to_string(subject_template, context or {})
    return " ".join(rendered.splitlines()).strip()


def _render_body(body_template: str, context: dict | None = None) -> str:
    return render_to_string(body_template, context or {})


def _infer_html_template(body_template: str) -> str | None:
    if body_template.endswith(".txt"):
        return body_template[: -len(".txt")] + ".html"
    return None


def _render_html(body_template: str, context: dict | None = None) -> str | None:
    html_template = _infer_html_template(body_template)
    if not html_template:
        return None
    try:
        return render_to_string(html_template, context or {})
    except TemplateDoesNotExist:
        return None


def send_templated_email(
    *,
    to_email: str,
    subject_template: str,
    body_template: str,
    context: dict | None = None,
    from_email: str | None = None,
    reply_to: str | None = None,
    tags: list[dict[str, str]] | None = None,
    idempotency_key: str | None = None,
    fail_silently: bool = False,  # noqa: ARG001 - kept for callsite compatibility
) -> str:
    """Render templates and send the email through the project transport.

    Returns the provider message id. ``fail_silently`` is accepted but ignored
    - failures bubble up so Celery can retry.
    """
    if not to_email:
        raise ValueError("to_email is required")

    subject = _render_subject(subject_template, context)
    text_body = _render_body(body_template, context)
    html_body = _render_html(body_template, context)
    if html_body is None:
        # Wrap the plain text in a minimal HTML shell so the transport always
        # gets an HTML part. This branch is only hit for templates that
        # haven't been upgraded to React Email yet.
        from html import escape

        html_body = f"<pre style=\"font-family:inherit;white-space:pre-wrap\">{escape(text_body)}</pre>"

    return send_email(
        to=to_email,
        subject=subject,
        html=html_body,
        text=text_body,
        from_email=from_email,
        reply_to=reply_to,
        tags=tags,
        idempotency_key=idempotency_key,
    )
