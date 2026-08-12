from django.conf import settings
from rest_framework.throttling import SimpleRateThrottle


class PasswordResetRequestThrottle(SimpleRateThrottle):
    scope = "password_reset_request"

    def get_rate(self):
        return settings.PASSWORD_RESET_REQUEST_THROTTLE_RATE

    def get_cache_key(self, request, view):
        email = str(request.data.get("email", "")).strip().lower()
        ident = self.get_ident(request)
        return self.cache_format % {
            "scope": self.scope,
            "ident": f"{ident}:{email}",
        }


class LoginThrottle(SimpleRateThrottle):
    scope = "login"

    def get_rate(self):
        return settings.LOGIN_THROTTLE_RATE

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class TokenRefreshThrottle(SimpleRateThrottle):
    scope = "token_refresh"

    def get_rate(self):
        return settings.TOKEN_REFRESH_THROTTLE_RATE

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class RegistrationThrottle(SimpleRateThrottle):
    scope = "registration"

    def get_rate(self):
        return settings.REGISTRATION_THROTTLE_RATE

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class EmailConfirmationResendThrottle(SimpleRateThrottle):
    scope = "email_confirmation_resend"

    def get_rate(self):
        return settings.EMAIL_CONFIRMATION_RESEND_THROTTLE_RATE

    def get_cache_key(self, request, view):
        email = str(request.data.get("email", "")).strip().lower()
        ident = self.get_ident(request)
        return self.cache_format % {
            "scope": self.scope,
            "ident": f"{ident}:{email}",
        }


class EmailConfirmThrottle(SimpleRateThrottle):
    """Caps brute-forcing of confirmation tokens. Keyed by IP + uid."""

    scope = "email_confirm"

    def get_rate(self):
        return settings.EMAIL_CONFIRM_THROTTLE_RATE

    def get_cache_key(self, request, view):
        uid = str(request.data.get("uid", "")).strip()
        ident = self.get_ident(request)
        return self.cache_format % {
            "scope": self.scope,
            "ident": f"{ident}:{uid}",
        }


class PasswordResetConfirmThrottle(SimpleRateThrottle):
    """Caps brute-forcing of password-reset tokens. Keyed by IP + uid."""

    scope = "password_reset_confirm"

    def get_rate(self):
        return settings.PASSWORD_RESET_CONFIRM_THROTTLE_RATE

    def get_cache_key(self, request, view):
        uid = str(request.data.get("uid", "")).strip()
        ident = self.get_ident(request)
        return self.cache_format % {
            "scope": self.scope,
            "ident": f"{ident}:{uid}",
        }


class LogoutThrottle(SimpleRateThrottle):
    """#75 - was previously unthrottled. LogoutView is AllowAny by design
    (the access token may be gone client-side by the time the user clicks
    log out, so we can't gate on IsAuthenticated), which left a write
    endpoint open for unbounded probing. An attacker who briefly has any
    refresh-token cookie value (shared computer, leaked log, etc.) could
    permanently invalidate that token; on its own that's a per-user DoS,
    but the unbounded surface also lets a script spray random cookie
    values to blacklist real ones it lucks into. Cap at IP-keyed
    30/min via LOGOUT_THROTTLE_RATE - generous enough for a normal user
    closing many tabs, tight enough that brute-force probing isn't free.
    """

    scope = "logout"

    def get_rate(self):
        return settings.LOGOUT_THROTTLE_RATE

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }
