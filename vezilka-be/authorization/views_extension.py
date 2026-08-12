"""Browser-extension sign-in.

The extension opens `/connect-extension` in a `launchWebAuthFlow` window; the user
logs in with the normal website flow; the page then calls `ExtensionTokenMintView`
(Bearer) to mint a **dedicated, revocable** extension token, which it hands back to
the extension through the browser's redirect channel. The extension stores the
refresh token and uses `Authorization: Bearer <access>` on the public donation API.

The token is a normal simplejwt pair (so it works with the stock JWTAuthentication
everywhere), but the refresh is long-lived and carries an `ext` marker claim, and
it is minted only for an allow-listed `redirect_uri` so a malicious page can't
trick a logged-in user into leaking a token to an attacker's extension.
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

import audit

EXTENSION_MARKER_CLAIM = "ext"


def redirect_uri_allowed(redirect_uri: str) -> bool:
    """A redirect_uri is allowed only if it starts with one of the configured
    prefixes (each extension's `chrome.identity.getRedirectURL()`), so tokens are
    never handed to an unknown extension. Empty allowlist ⇒ nothing allowed."""
    if not redirect_uri:
        return False
    return any(
        redirect_uri.startswith(prefix)
        for prefix in settings.EXTENSION_REDIRECT_URI_ALLOWLIST
        if prefix
    )


class ExtensionTokenMintView(APIView):
    """POST {redirect_uri} (Bearer) → a fresh extension token pair for the
    signed-in user."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        redirect_uri = (request.data.get("redirect_uri") or "").strip()
        if not redirect_uri_allowed(redirect_uri):
            return Response(
                {"detail": "redirect_uri is not allowed."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        refresh = RefreshToken.for_user(request.user)
        refresh[EXTENSION_MARKER_CLAIM] = True
        refresh.set_exp(
            lifetime=timedelta(days=settings.EXTENSION_TOKEN_LIFETIME_DAYS)
        )
        access = refresh.access_token
        audit.log(
            "extension.token_minted",
            request=request,
            metadata={"redirect_uri": redirect_uri},
        )
        return Response(
            {
                "refresh": str(refresh),
                "access": str(access),
                "accessExpiresIn": int(access.lifetime.total_seconds()),
                "redirectUri": redirect_uri,
            }
        )


class ExtensionTokenRefreshSerializer(TokenRefreshSerializer):
    """Refresh an extension token WITHOUT rotating it.

    The stock serializer honours the global `ROTATE_REFRESH_TOKENS` +
    `BLACKLIST_AFTER_ROTATION`, which are right for the website but wrong here for
    two reasons:

    1. It blacklists the presented token and returns a new one. The extension
       stores its refresh token once and re-presents it, so the second refresh
       would fail and sign the user out — and with anonymous donation off, a
       signed-out extension cannot donate at all.
    2. Rotation re-stamps expiry with a bare `set_exp()`, which reads
       `RefreshToken.lifetime` (the 7-day website `REFRESH_TOKEN_LIFETIME`) and so
       silently discards the ~90-day lifetime `ExtensionTokenMintView` set.

    The extension also refreshes from several concurrent donation paths with no
    mutex, so two simultaneous 401s would race and one would blacklist the other's
    token. Revocation stays available and explicit through
    `ExtensionTokenRevokeView`.

    The stock user-active check (`CHECK_USER_IS_ACTIVE` /
    `USER_AUTHENTICATION_RULE`) is preserved — a deactivated user must stop
    getting access tokens.
    """

    def validate(self, attrs):
        refresh = self.token_class(attrs["refresh"])

        user_id = refresh.payload.get(api_settings.USER_ID_CLAIM, None)
        if user_id and (
            user := get_user_model().objects.get(
                **{api_settings.USER_ID_FIELD: user_id}
            )
        ):
            if not api_settings.USER_AUTHENTICATION_RULE(user):
                raise AuthenticationFailed(
                    self.error_messages["no_active_account"],
                    "no_active_account",
                )

        return {"access": str(refresh.access_token)}


class ExtensionTokenRefreshView(TokenRefreshView):
    """Body-based refresh — the extension holds its refresh token itself (unlike
    the website, which keeps it in an HttpOnly cookie), so it POSTs
    {"refresh": ...} and gets a new access token. Non-rotating: see the
    serializer."""

    serializer_class = ExtensionTokenRefreshSerializer


class ExtensionTokenRevokeView(APIView):
    """POST {refresh} → blacklist it (extension 'disconnect'). Possession of the
    refresh token is the authority to revoke it, so no auth is required."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        raw = (request.data.get("refresh") or "").strip()
        if not raw:
            return Response(
                {"detail": "refresh is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            RefreshToken(raw).blacklist()
        except TokenError:
            pass  # already invalid / blacklisted — idempotent
        return Response(status=status.HTTP_204_NO_CONTENT)
