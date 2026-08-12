"""OAuth helpers - token verification, username generation, and the
provider-agnostic resolve-or-create flow shared by Google + Meta (and any
future provider like GitHub).

The frontend exchanges a third-party credential (Google ID token, Facebook
access token, …) at our backend; we verify it, look up the SocialAccount,
and either reuse an existing Vezilka user, auto-link to one matching by
verified email, or create a fresh user. We then issue our own JWT pair.
"""

import logging
import re
import uuid

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests

from .models import SocialAccount

logger = logging.getLogger(__name__)

# Pinned to a recent Graph API version. Bump as Meta deprecates older
# versions (~2yr cycle); the endpoint contract (debug_token + /me?fields)
# is stable across this generation.
FACEBOOK_GRAPH_VERSION = "v21.0"

# Network timeouts kept tight - these are blocking calls inside a request
# path. Two seconds connect, five total. If FB is slow, surfacing a 500 to
# the user is better than letting the gunicorn worker hang for 30s.
FACEBOOK_REQUEST_TIMEOUT = (2, 5)

User = get_user_model()

# Max length for User.username - mirrors models.User.username max_length.
USERNAME_MAX_LENGTH = 48

# Three string branch labels returned by resolve_or_create_user_from_oauth.
# View code uses these to decide which audit event(s) to emit.
BRANCH_MATCHED_BY_SUB = "matched_by_sub"
BRANCH_AUTO_LINKED_BY_EMAIL = "auto_linked_by_email"
BRANCH_CREATED_NEW_USER = "created_new_user"


class OAuthEmailUnverifiedError(Exception):
    """Raised when an IdP says ``email_verified=False`` for an email that
    already belongs to a Vezilka user.

    Auto-linking in that case would let an attacker hijack the existing
    account by claiming an unverified secondary email at the IdP. The view
    handles this by returning 400 with ``code="email_not_verified_at_idp"``
    and asking the user to log in with their password and link from
    /profile.
    """


def verify_facebook_access_token(access_token: str) -> dict:
    """Verify a Facebook user access token against the Graph API and fetch
    the basic profile fields we need.

    Two-call flow:

      1. ``debug_token`` confirms the token was issued for OUR app (the
         ``app_id`` in the response must match ``FACEBOOK_APP_ID``) and is
         valid (not expired, not revoked). The app-access-token used to
         authenticate that call is ``<APP_ID>|<APP_SECRET>``.
      2. ``/me?fields=id,email,first_name,last_name`` fetches the user.

    Returns a dict with normalised keys:
      ``id`` (FB UID, str), ``email`` (str or None), ``first_name``,
      ``last_name``.

    Raises ``ValueError`` for: unconfigured app, network/timeout errors,
    invalid token, app-mismatch, or missing required profile fields.

    Note on email: FB only returns the ``email`` field for users whose
    email has been verified by Facebook. Its absence is a legitimate state
    (the ~5% phone-only case), not a failure - callers handle that
    upstream in ``resolve_or_create_user_from_oauth`` by passing
    ``email=None`` through.
    """
    app_id = settings.FACEBOOK_APP_ID
    app_secret = settings.FACEBOOK_APP_SECRET
    if not app_id or not app_secret:
        raise ValueError(
            "Meta OAuth is not configured "
            "(FACEBOOK_APP_ID / FACEBOOK_APP_SECRET missing)."
        )

    app_access_token = f"{app_id}|{app_secret}"
    base = f"https://graph.facebook.com/{FACEBOOK_GRAPH_VERSION}"

    # 1) Validate the token belongs to our app.
    try:
        debug_resp = requests.get(
            f"{base}/debug_token",
            params={"input_token": access_token, "access_token": app_access_token},
            timeout=FACEBOOK_REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        logger.warning("Facebook debug_token network error: %s", exc)
        raise ValueError("Could not reach Facebook to verify the token.") from exc

    if debug_resp.status_code != 200:
        raise ValueError(
            f"Facebook rejected debug_token (HTTP {debug_resp.status_code})."
        )
    try:
        debug_data = debug_resp.json().get("data", {})
    except ValueError as exc:
        raise ValueError("Facebook returned malformed debug_token payload.") from exc

    if not debug_data.get("is_valid"):
        raise ValueError("Facebook token is invalid or expired.")
    # `app_id` in the debug response is a string. Compare loosely so
    # FACEBOOK_APP_ID can be set either as the bare numeric ID or as a
    # string in .env.
    if str(debug_data.get("app_id")) != str(app_id):
        raise ValueError("Facebook token was issued for a different app.")

    user_id = str(debug_data.get("user_id") or "")
    if not user_id:
        raise ValueError("Facebook debug_token response has no user_id.")

    # 2) Fetch the profile.
    try:
        me_resp = requests.get(
            f"{base}/me",
            params={
                "fields": "id,email,first_name,last_name",
                "access_token": access_token,
            },
            timeout=FACEBOOK_REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        logger.warning("Facebook /me network error: %s", exc)
        raise ValueError("Could not reach Facebook to fetch the profile.") from exc

    if me_resp.status_code != 200:
        raise ValueError(f"Facebook /me failed (HTTP {me_resp.status_code}).")
    try:
        me_data = me_resp.json()
    except ValueError as exc:
        raise ValueError("Facebook returned malformed /me payload.") from exc

    # Defensive: the `id` from /me should match debug_token's `user_id`.
    # If they don't, something is wrong with the token or our request - bail.
    if str(me_data.get("id") or "") != user_id:
        raise ValueError("Facebook /me id does not match debug_token user_id.")

    return {
        "id": user_id,
        "email": (me_data.get("email") or "").strip() or None,
        "first_name": me_data.get("first_name") or "",
        "last_name": me_data.get("last_name") or "",
    }


def verify_google_id_token(token: str) -> dict:
    """Verify a Google ID token and return the decoded payload (id_info).

    Raises ``ValueError`` if the token is invalid or not intended for this
    app's GOOGLE_CLIENT_ID.
    """
    if not settings.GOOGLE_CLIENT_ID:
        raise ValueError("Google OAuth is not configured (GOOGLE_CLIENT_ID missing).")

    request = google_requests.Request()
    id_info = id_token.verify_oauth2_token(
        token,
        request,
        settings.GOOGLE_CLIENT_ID,
    )

    if id_info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise ValueError("Invalid issuer.")

    return id_info


def _make_username_from_email(email: str) -> str:
    """Fallback when IdP name fields are unusable. Strip non-word chars from
    the email-local part, keep dots."""
    local = email.split("@")[0]
    safe = re.sub(r"[^\w.]", "", local, flags=re.UNICODE)[:USERNAME_MAX_LENGTH]
    return safe or "user"


def generate_username_from_name(
    first_name: str, last_name: str, email: str | None = None
) -> str:
    """Build a unique ``Firstname_Lastname`` username from IdP name fields.

    Behaviour:
      * Strips non-word characters (preserves Latin + Cyrillic + digits;
        drops spaces, apostrophes, emoji, punctuation).
      * Preserves IdP casing - Cyrillic names stay Cyrillic.
      * Falls back to whichever name half survives sanitisation; if both
        are empty, falls back to email-local; if no email, falls back to
        ``"user"``.
      * Appends ``_1``, ``_2``, ... up to ``_999`` on collision.
      * Past 999 collisions (vanishingly unlikely), appends an 8-char hex
        suffix.

    NB: this is invoked by ``resolve_or_create_user_from_oauth`` at User
    creation time, bypassing the DRF-layer ``validate_username_value``. That
    bypass is deliberate - synthetic usernames must be insertable even if
    they collide with a reserved word like ``Admin_Smith``, because the user
    can rename later via /profile.
    """
    first_clean = re.sub(r"\W", "", first_name or "", flags=re.UNICODE)
    last_clean = re.sub(r"\W", "", last_name or "", flags=re.UNICODE)

    if first_clean and last_clean:
        base = f"{first_clean}_{last_clean}"
    elif first_clean:
        base = first_clean
    elif last_clean:
        base = last_clean
    elif email:
        base = _make_username_from_email(email)
    else:
        base = "user"

    # Trim the base so it can fit a ``_NNN`` suffix without exceeding the
    # 48-char column limit. The suffix loop also re-trims defensively below.
    base = base[: USERNAME_MAX_LENGTH - 4] or "user"

    if not User.objects.filter(username=base).exists():
        return base

    for i in range(1, 1000):
        suffix = f"_{i}"
        candidate = f"{base[: USERNAME_MAX_LENGTH - len(suffix)]}{suffix}"
        if not User.objects.filter(username=candidate).exists():
            return candidate

    # Vanishingly unlikely fallback for >999 same-base collisions.
    return f"{base[: USERNAME_MAX_LENGTH - 9]}_{uuid.uuid4().hex[:8]}"


def _do_resolve_or_create(
    *,
    provider: str,
    provider_uid: str,
    email: str | None,
    email_verified: bool,
    first_name: str,
    last_name: str,
) -> tuple[User, SocialAccount, str]:
    """Inner implementation of resolve_or_create_user_from_oauth - kept
    separate so the outer can wrap it in atomic + retry-on-IntegrityError.
    """
    # Branch 1: SocialAccount lookup by (provider, provider_uid). If we've
    # seen this third-party identity before, we already know the Vezilka
    # user. Update last_login_at + email_at_link (snapshot stays fresh on
    # IdP-side email changes, but does NOT propagate to User.email).
    social = (
        SocialAccount.objects.select_for_update()
        .filter(provider=provider, provider_uid=provider_uid)
        .select_related("user")
        .first()
    )
    if social is not None:
        update_fields = ["last_login_at"]
        social.last_login_at = timezone.now()
        if email and social.email_at_link != email:
            social.email_at_link = email
            update_fields.append("email_at_link")
        social.save(update_fields=update_fields)
        return social.user, social, BRANCH_MATCHED_BY_SUB

    # Normalised email lookup. Empty string → None so the Postgres UNIQUE
    # constraint sees NULL (which it allows multiple of) rather than a
    # collision-prone empty string.
    normalised_email = User.objects.normalize_email(email) if email else None

    # Branch 2: existing user by verified email → auto-link.
    if normalised_email:
        existing_user = (
            User.objects.select_for_update()
            .filter(email__iexact=normalised_email)
            .first()
        )
        if existing_user is not None:
            if not email_verified:
                # Refuse: would let an attacker hijack the existing account
                # via an unverified secondary email at the IdP.
                raise OAuthEmailUnverifiedError(
                    f"IdP says email_verified=False for {normalised_email} "
                    f"but a Vezilka user with that email exists."
                )

            # Trust the IdP: the user really owns that email. Activate +
            # stamp email_confirmed_at if they weren't already (e.g. a
            # password account that never clicked the confirmation link).
            update_fields = []
            if not existing_user.is_active:
                existing_user.is_active = True
                update_fields.append("is_active")
            if existing_user.email_confirmed_at is None:
                existing_user.email_confirmed_at = timezone.now()
                update_fields.append("email_confirmed_at")
            if update_fields:
                existing_user.save(update_fields=update_fields)

            social = SocialAccount.objects.create(
                user=existing_user,
                provider=provider,
                provider_uid=provider_uid,
                email_at_link=normalised_email,
                last_login_at=timezone.now(),
            )
            return existing_user, social, BRANCH_AUTO_LINKED_BY_EMAIL

    # Branch 3: create a fresh User + SocialAccount. New OAuth users get an
    # unusable password (passed implicitly via password=None to create_user).
    # Names get truncated to model max_lengths; empty first_name falls back
    # to email-local or "User".
    safe_first = (first_name or "").strip()[:30]
    safe_last = (last_name or "").strip()[:48]
    if not safe_first:
        safe_first = (
            _make_username_from_email(normalised_email)[:30]
            if normalised_email
            else "User"
        )

    username = generate_username_from_name(safe_first, safe_last, normalised_email)

    new_user = User.objects.create_user(
        email=normalised_email,
        username=username,
        password=None,  # unusable password - OAuth user can later set one
        first_name=safe_first,
        last_name=safe_last,
        is_active=True,
        email_confirmed_at=timezone.now() if normalised_email else None,
    )
    social = SocialAccount.objects.create(
        user=new_user,
        provider=provider,
        provider_uid=provider_uid,
        email_at_link=normalised_email,
        last_login_at=timezone.now(),
    )
    return new_user, social, BRANCH_CREATED_NEW_USER


def resolve_or_create_user_from_oauth(
    *,
    provider: str,
    provider_uid: str,
    email: str | None,
    email_verified: bool,
    first_name: str = "",
    last_name: str = "",
) -> tuple[User, SocialAccount, str]:
    """Find an existing Vezilka user by IdP identity (or by verified email),
    or create one. Returns ``(user, social_account, branch)`` where branch
    is one of the ``BRANCH_*`` constants above so the caller can emit the
    right audit events.

    Wrapped in ``transaction.atomic()`` with ``select_for_update()`` on the
    SocialAccount and User lookups. On race-induced IntegrityError, retries
    once - the second call's lookup will see the row the racing request
    just committed.

    Raises ``OAuthEmailUnverifiedError`` when ``email_verified=False`` AND
    an existing user has that email (the auto-link security gate).
    """
    try:
        with transaction.atomic():
            return _do_resolve_or_create(
                provider=provider,
                provider_uid=provider_uid,
                email=email,
                email_verified=email_verified,
                first_name=first_name,
                last_name=last_name,
            )
    except IntegrityError:
        # Race lost - another concurrent request created the SocialAccount
        # or User row we'd have created. Retry; the lookup in branch 1 (or
        # the auto-link branch) will now find it.
        with transaction.atomic():
            return _do_resolve_or_create(
                provider=provider,
                provider_uid=provider_uid,
                email=email,
                email_verified=email_verified,
                first_name=first_name,
                last_name=last_name,
            )
