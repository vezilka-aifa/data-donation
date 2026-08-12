"""Google reCAPTCHA v2 ("I'm not a robot") server-side verification.

Anonymous-facing forms (login, register, password reset, contact) send a
`recaptcha_token` (the `g-recaptcha-response`) which we verify against Google's
siteverify endpoint via the `RecaptchaRequired` DRF permission.

Gated/dormant: when `RECAPTCHA_SECRET_KEY` is empty the verifier passes through,
so the feature ships inert and is activated by provisioning keys (mirrors the
GOOGLE_CLIENT_ID / M365-console-fallback conventions in settings.py).
"""

import logging

import requests
from django.conf import settings
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission

from audit import helpers as audit

logger = logging.getLogger(__name__)

RECAPTCHA_VERIFY_URL = "https://www.google.com/recaptcha/api/siteverify"
# (connect, read) - blocking request-path call; keep it tight like the
# Facebook debug_token verification in authorization/utils.py.
RECAPTCHA_TIMEOUT = (2, 5)


def verify_recaptcha_token(token, *, remote_ip=None) -> bool:
    """Verify a reCAPTCHA v2 response token.

    Returns True when verification passes OR when reCAPTCHA is not configured
    (dormant). A definitive negative verdict from Google returns False. A
    transport error fails OPEN (returns True) so a reCAPTCHA outage can't lock
    users out of login - the per-endpoint DRF throttles remain the backstop.
    """
    secret = settings.RECAPTCHA_SECRET_KEY
    if not secret:
        return True  # dormant - no key configured

    if not token or not isinstance(token, str):
        return False

    data = {"secret": secret, "response": token.strip()}
    if remote_ip:
        data["remoteip"] = remote_ip

    try:
        response = requests.post(
            RECAPTCHA_VERIFY_URL, data=data, timeout=RECAPTCHA_TIMEOUT
        )
    except requests.RequestException as exc:
        # Fail open: don't take down auth/contact if Google is unreachable.
        logger.warning("reCAPTCHA siteverify network error (failing open): %s", exc)
        return True

    if response.status_code != 200:
        logger.warning(
            "reCAPTCHA siteverify HTTP %s (failing open)", response.status_code
        )
        return True

    try:
        payload = response.json()
    except ValueError:
        logger.warning("reCAPTCHA siteverify returned non-JSON (failing open)")
        return True

    if payload.get("success") is True:
        return True

    logger.info("reCAPTCHA verification failed: %s", payload.get("error-codes"))
    return False


class RecaptchaRequired(BasePermission):
    """Require a valid `recaptcha_token` on the request body.

    No-op when reCAPTCHA is unconfigured (verify_recaptcha_token returns True).
    Runs before throttles and serializer validation - like the contact honeypot,
    it rejects before any serializer error can leak.

    On failure it raises a 400 ValidationError (not the bool-return path, which
    DRF turns into 401/403 inconsistently depending on a view's authentication
    classes - and a 401 here could be mistaken for an expired session by the FE).
    """

    message = "Потврдата дека не сте робот е неуспешна. Обидете се повторно."

    def has_permission(self, request, view):
        token = request.data.get("recaptcha_token", "")
        if verify_recaptcha_token(token, remote_ip=audit._client_ip(request)):
            return True
        raise ValidationError({"recaptcha_token": [self.message]}, code="recaptcha_failed")
