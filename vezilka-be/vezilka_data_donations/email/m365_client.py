"""Send transactional email via Microsoft Graph + MSAL client-credentials.

Replaces the previous Resend-backed transport. Calls
``POST /v1.0/users/{M365_SENDER_UPN}/sendMail`` with an OAuth 2.0 token
acquired through the client-credentials flow. The Entra ID app's
``Mail.Send`` (Application) permission is scoped to the single sender
mailbox via ``ApplicationAccessPolicy`` on the tenant side, so this code
cannot send as any other address even if it tried.

When ``AZURE_CLIENT_SECRET`` is empty (typical in local development) we
fall back to Django's configured ``EMAIL_BACKEND`` - usually the console
backend - so devs can see the rendered email in stdout without needing
real M365 credentials.

The public ``send_email`` signature is intentionally a drop-in for the
old Resend client; ``tags`` and ``idempotency_key`` are accepted for
call-site compatibility but no-ops here (Graph has no first-class
equivalent worth wiring for our volume).
"""

from __future__ import annotations

import logging
from typing import Iterable

import msal
import requests
from django.conf import settings
from django.core.mail import EmailMultiAlternatives

logger = logging.getLogger(__name__)

_GRAPH_SCOPE = "https://graph.microsoft.com/.default"
_GRAPH_SEND_URL_TEMPLATE = "https://graph.microsoft.com/v1.0/users/{upn}/sendMail"


class TransientGraphError(Exception):
    """Graph returned 429/503/504 - Celery should retry with backoff."""


# Treat these as transient - the Celery task layer auto-retries them.
TRANSIENT_EMAIL_ERRORS: tuple[type[Exception], ...] = (
    TransientGraphError,
    requests.exceptions.ConnectionError,
    requests.exceptions.Timeout,
)


# Module-level objects so connection pools and the MSAL in-memory token
# cache are reused across calls. MSAL's ConfidentialClientApplication
# caches tokens for their full lifetime (~1h) and refreshes on demand -
# instantiating a fresh one per send would defeat that.
_session = requests.Session()

# Cached by (tenant, client_id, secret) so override_settings in tests
# transparently picks up a different instance without bleeding token cache.
_msal_app_cache: dict[
    tuple[str, str, str], msal.ConfidentialClientApplication
] = {}


def _get_msal_app() -> msal.ConfidentialClientApplication:
    key = (
        settings.AZURE_TENANT_ID,
        settings.AZURE_CLIENT_ID,
        settings.AZURE_CLIENT_SECRET,
    )
    app = _msal_app_cache.get(key)
    if app is None:
        app = msal.ConfidentialClientApplication(
            client_id=settings.AZURE_CLIENT_ID,
            client_credential=settings.AZURE_CLIENT_SECRET,
            authority=f"https://login.microsoftonline.com/{settings.AZURE_TENANT_ID}",
        )
        _msal_app_cache[key] = app
    return app


def _acquire_token() -> str:
    app = _get_msal_app()
    result = app.acquire_token_for_client(scopes=[_GRAPH_SCOPE])
    if "access_token" not in result:
        raise RuntimeError(
            "MSAL token acquisition failed: "
            f"{result.get('error')}: {result.get('error_description')}"
        )
    return result["access_token"]


def _normalise_recipients(to: str | Iterable[str]) -> list[str]:
    if isinstance(to, str):
        return [to]
    recipients = [addr for addr in to if addr]
    if not recipients:
        raise ValueError("send_email requires at least one recipient")
    return recipients


def _send_via_django_backend(
    *,
    to: list[str],
    subject: str,
    html: str,
    text: str | None,
    from_email: str,
    reply_to: str | None,
) -> str:
    """Dev fallback when AZURE_CLIENT_SECRET is not configured."""
    message = EmailMultiAlternatives(
        subject=subject,
        body=text or "",
        from_email=from_email,
        to=to,
        reply_to=[reply_to] if reply_to else None,
    )
    if html:
        message.attach_alternative(html, "text/html")
    message.send(fail_silently=False)
    return "dev-fallback"


def _build_graph_payload(
    *,
    recipients: list[str],
    subject: str,
    html: str,
    text: str | None,
    sender_upn: str,
    display_name: str | None,
    reply_to: str | None,
) -> dict:
    from_address: dict[str, str] = {"address": sender_upn}
    if display_name:
        from_address["name"] = display_name

    message: dict = {
        "subject": subject,
        # Graph requires a single body. The previous Resend pipeline shipped
        # both HTML and text parts; Graph derives plaintext from the HTML on
        # the recipient side when needed, so HTML is the better fidelity choice
        # (the text alternative is already wrapped into the HTML via <pre> for
        # text-only templates - see emailing.py).
        "body": {"contentType": "HTML", "content": html},
        "from": {"emailAddress": from_address},
        "toRecipients": [
            {"emailAddress": {"address": addr}} for addr in recipients
        ],
    }
    if reply_to:
        message["replyTo"] = [{"emailAddress": {"address": reply_to}}]
    # Suppress retention in the shared mailbox's Sent Items - this is
    # transactional traffic, we don't want the folder to grow unbounded.
    return {"message": message, "saveToSentItems": False}


def send_email(
    *,
    to: str | Iterable[str],
    subject: str,
    html: str,
    text: str | None = None,
    tags: list[dict[str, str]] | None = None,  # noqa: ARG001 - callsite compat
    idempotency_key: str | None = None,  # noqa: ARG001 - callsite compat
    from_email: str | None = None,
    reply_to: str | None = None,
) -> str:
    """Send a transactional email via Microsoft Graph.

    Returns Graph's ``request-id`` response header (a GUID Microsoft Support
    needs if delivery breaks), or ``"dev-fallback"`` when the dev console
    backend handled the message instead.

    Raises ``TransientGraphError`` for 429/5xx responses, network/timeout
    errors via ``requests.exceptions`` - the Celery task layer treats these
    as retryable via ``TRANSIENT_EMAIL_ERRORS``. Permanent failures raise
    ``requests.HTTPError`` (bad request, unauthorised, etc.) and should
    bubble all the way up so they fail loudly. ``ValueError`` is raised for
    client-side input errors (no recipients, missing config).
    """
    recipients = _normalise_recipients(to)

    sender_upn = (from_email or settings.M365_SENDER_UPN or "").strip()
    if not sender_upn:
        raise ValueError("M365_SENDER_UPN is not configured")
    display_name = getattr(settings, "M365_FROM_DISPLAY_NAME", "") or None
    reply = reply_to or settings.M365_REPLY_TO

    if not settings.AZURE_CLIENT_SECRET:
        logger.info(
            "AZURE_CLIENT_SECRET not set - falling back to Django EMAIL_BACKEND for %s",
            recipients,
        )
        return _send_via_django_backend(
            to=recipients,
            subject=subject,
            html=html,
            text=text,
            from_email=sender_upn,
            reply_to=reply,
        )

    payload = _build_graph_payload(
        recipients=recipients,
        subject=subject,
        html=html,
        text=text,
        sender_upn=sender_upn,
        display_name=display_name,
        reply_to=reply,
    )

    token = _acquire_token()
    url = _GRAPH_SEND_URL_TEMPLATE.format(upn=sender_upn)
    try:
        response = _session.post(
            url,
            json=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            timeout=settings.EMAIL_TIMEOUT,
        )
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
        logger.exception("Network error calling Graph sendMail for %s", recipients)
        raise

    if response.status_code == 202:
        request_id = response.headers.get("request-id") or response.headers.get(
            "client-request-id", ""
        )
        logger.info("Graph accepted message %s for %s", request_id, recipients)
        return request_id

    # 429 + 5xx are transient - let Celery retry.
    if response.status_code == 429 or 500 <= response.status_code < 600:
        logger.warning(
            "Graph sendMail returned transient %s for %s: %s",
            response.status_code,
            recipients,
            response.text[:500],
        )
        raise TransientGraphError(
            f"Graph sendMail {response.status_code}: {response.text[:500]}"
        )

    # 4xx (other than 429) is permanent - fail loudly.
    logger.error(
        "Graph sendMail failed %s for %s: %s",
        response.status_code,
        recipients,
        response.text[:500],
    )
    response.raise_for_status()
    # Unreachable - raise_for_status raises on 4xx/5xx - but mypy doesn't
    # know that. Keep it explicit so a future refactor doesn't drop the
    # error path silently.
    raise RuntimeError(
        f"Unexpected Graph sendMail status {response.status_code}"
    )
