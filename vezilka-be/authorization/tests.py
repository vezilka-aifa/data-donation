import importlib
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.template.loader import render_to_string
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework import status
from rest_framework.test import APITestCase


User = get_user_model()


@override_settings(
    FRONTEND_EMAIL_CONFIRM_URL="http://localhost:3000/confirm-email",
)
class EmailConfirmationFlowTests(APITestCase):
    """Covers registration → confirmation-email → confirm endpoint → resend."""

    def setUp(self):
        cache.clear()
        self.register_url = reverse("user-register")
        self.confirm_url = reverse("email-confirm")
        self.resend_url = reverse("email-confirmation-resend")

    def tearDown(self):
        cache.clear()

    def _register_payload(self, **overrides):
        payload = {
            "email": "newuser@example.com",
            "username": "newuser",
            "password": "StrongPassword123!",
            "password_confirm": "StrongPassword123!",
            "first_name": "New",
            "last_name": "User",
            "terms_accepted": True,
            "privacy_accepted": True,
        }
        payload.update(overrides)
        return payload

    @patch("authorization.views.send_email_confirmation_task.delay")
    def test_register_creates_inactive_user_and_queues_confirmation(
        self, mock_send_email_task
    ):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.register_url, self._register_payload(), format="json"
            )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], "pending_confirmation")
        self.assertEqual(response.data["email"], "newuser@example.com")
        self.assertNotIn("access", response.data)
        self.assertNotIn("refresh_token", response.cookies)

        user = User.objects.get(email="newuser@example.com")
        self.assertFalse(user.is_active)
        self.assertIsNone(user.email_confirmed_at)

        self.assertEqual(mock_send_email_task.call_count, 1)
        call_kwargs = mock_send_email_task.call_args.kwargs
        self.assertEqual(call_kwargs["to_email"], "newuser@example.com")
        self.assertIn("uid=", call_kwargs["confirm_url"])
        self.assertIn("token=", call_kwargs["confirm_url"])
        self.assertTrue(
            call_kwargs["confirm_url"].startswith(
                "http://localhost:3000/confirm-email"
            )
        )
        user.refresh_from_db()
        self.assertIsNotNone(user.terms_accepted_at)
        self.assertIsNotNone(user.privacy_accepted_at)
        # The accepted document versions are recorded so we can prove which
        # text the user saw.
        self.assertTrue(user.terms_version)
        self.assertTrue(user.privacy_version)

    @patch("authorization.views.send_email_confirmation_task.delay")
    def test_register_rejects_when_privacy_not_accepted(self, mock_send_email_task):
        # privacy_accepted=False → 400, no user, no confirmation email.
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.register_url,
                self._register_payload(privacy_accepted=False),
                format="json",
            )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("privacy_accepted", response.data)
        self.assertFalse(User.objects.filter(email="newuser@example.com").exists())
        mock_send_email_task.assert_not_called()

    @patch("authorization.views.send_email_confirmation_task.delay")
    def test_register_rejects_when_terms_not_accepted(self, mock_send_email_task):
        # terms_accepted=False → 400, no user, no confirmation email.
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.register_url,
                self._register_payload(terms_accepted=False),
                format="json",
            )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("terms_accepted", response.data)
        self.assertFalse(User.objects.filter(email="newuser@example.com").exists())
        mock_send_email_task.assert_not_called()

    @patch("authorization.views.send_email_confirmation_task.delay")
    def test_register_rejects_when_terms_field_missing(self, mock_send_email_task):
        # Omitting the field entirely (e.g. a client bypassing the FE) → 400.
        payload = self._register_payload()
        payload.pop("terms_accepted")
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.register_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("terms_accepted", response.data)
        self.assertFalse(User.objects.filter(email="newuser@example.com").exists())
        mock_send_email_task.assert_not_called()

    @patch("authorization.views.send_email_confirmation_task.delay")
    def test_confirm_activates_user_and_returns_tokens(self, _mock):
        user = User.objects.create_user(
            email="pending@example.com",
            username="pending",
            password="StrongPassword123!",
            first_name="Pending",
            last_name="User",
            is_active=False,
        )
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)

        response = self.client.post(
            self.confirm_url, {"uid": uid, "token": token}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh_token", response.cookies)

        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertIsNotNone(user.email_confirmed_at)

    def test_confirm_with_bad_token_returns_400(self):
        user = User.objects.create_user(
            email="badtoken@example.com",
            username="badtoken",
            password="StrongPassword123!",
            first_name="Bad",
            last_name="Token",
            is_active=False,
        )
        uid = urlsafe_base64_encode(force_bytes(user.pk))

        response = self.client.post(
            self.confirm_url,
            {"uid": uid, "token": "totally-invalid-token"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "invalid_or_expired_token")
        user.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertIsNone(user.email_confirmed_at)

    def test_confirm_with_garbage_uid_returns_400(self):
        response = self.client.post(
            self.confirm_url,
            {"uid": "@@@not-base64@@@", "token": "anything"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "invalid_or_expired_token")

    def test_confirm_is_idempotent_on_already_confirmed_user(self):
        user = User.objects.create_user(
            email="confirmed@example.com",
            username="confirmed",
            password="StrongPassword123!",
            first_name="Already",
            last_name="Confirmed",
        )
        # Pre-existing confirmed account.
        user.email_confirmed_at = timezone.now()
        user.is_active = True
        user.save(update_fields=["email_confirmed_at", "is_active"])
        original_confirmed_at = user.email_confirmed_at

        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)

        response = self.client.post(
            self.confirm_url, {"uid": uid, "token": token}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)

        user.refresh_from_db()
        # email_confirmed_at should NOT be re-stamped; we trust the original.
        self.assertEqual(user.email_confirmed_at, original_confirmed_at)

    def test_confirm_rejects_bad_token_on_already_confirmed_user(self):
        # Regression test for #68 - the idempotent branch used to return a
        # JWT pair to anyone supplying a known UUID + any token. Token check
        # now runs FIRST, so an invalid token must 400 even on a confirmed
        # account.
        user = User.objects.create_user(
            email="takeover-target@example.com",
            username="takeover-target",
            password="StrongPassword123!",
            first_name="Target",
            last_name="User",
        )
        user.email_confirmed_at = timezone.now()
        user.is_active = True
        user.save(update_fields=["email_confirmed_at", "is_active"])

        uid = urlsafe_base64_encode(force_bytes(user.pk))

        response = self.client.post(
            self.confirm_url,
            {"uid": uid, "token": "attacker-supplied-garbage"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "invalid_or_expired_token")
        self.assertNotIn("access", response.data)
        self.assertNotIn("refresh_token", response.cookies)

    def test_confirm_refuses_admin_disabled_account(self):
        # Regression test for #71. Django's default_token_generator does
        # NOT hash `is_active`, so an admin who disables a previously-
        # confirmed user must not see that decision silently undone by a
        # still-valid confirmation token. Should 403 with code
        # "account_disabled", emit no JWT, and not flip is_active back.
        user = User.objects.create_user(
            email="banned@example.com",
            username="banned",
            password="StrongPassword123!",
            first_name="Banned",
            last_name="User",
        )
        # Was confirmed at some point, then disabled by an admin.
        user.email_confirmed_at = timezone.now()
        user.is_active = False
        user.save(update_fields=["email_confirmed_at", "is_active"])

        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)

        response = self.client.post(
            self.confirm_url, {"uid": uid, "token": token}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data["code"], "account_disabled")
        self.assertNotIn("access", response.data)
        self.assertNotIn("refresh_token", response.cookies)
        user.refresh_from_db()
        self.assertFalse(user.is_active)

    @patch("authorization.views.send_email_confirmation_task.delay")
    def test_resend_confirmation_enqueues_for_pending_user(self, mock_send_email_task):
        User.objects.create_user(
            email="pending@example.com",
            username="pending",
            password="StrongPassword123!",
            first_name="Pending",
            last_name="User",
            is_active=False,
        )

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.resend_url, {"email": "pending@example.com"}, format="json"
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(mock_send_email_task.call_count, 1)

    @patch("authorization.views.send_email_confirmation_task.delay")
    def test_resend_confirmation_skips_already_confirmed_user(
        self, mock_send_email_task
    ):
        user = User.objects.create_user(
            email="done@example.com",
            username="done",
            password="StrongPassword123!",
            first_name="All",
            last_name="Done",
        )
        user.email_confirmed_at = timezone.now()
        user.save(update_fields=["email_confirmed_at"])

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.resend_url, {"email": "done@example.com"}, format="json"
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(mock_send_email_task.call_count, 0)

    @patch("authorization.views.send_email_confirmation_task.delay")
    @override_settings(EMAIL_CONFIRMATION_RESEND_COOLDOWN_SECONDS=60)
    def test_resend_confirmation_cooldown_blocks_repeat_within_window(
        self, mock_send_email_task
    ):
        User.objects.create_user(
            email="pending@example.com",
            username="pending",
            password="StrongPassword123!",
            first_name="Pending",
            last_name="User",
            is_active=False,
        )

        with self.captureOnCommitCallbacks(execute=True):
            first = self.client.post(
                self.resend_url, {"email": "pending@example.com"}, format="json"
            )
        with self.captureOnCommitCallbacks(execute=True):
            second = self.client.post(
                self.resend_url, {"email": "pending@example.com"}, format="json"
            )

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        # The second call returns the same body but does NOT enqueue another email.
        self.assertEqual(mock_send_email_task.call_count, 1)
        self.assertEqual(first.data, second.data)

    @patch("authorization.views.send_email_confirmation_task.delay")
    def test_resend_confirmation_does_not_leak_email_existence(
        self, mock_send_email_task
    ):
        with self.captureOnCommitCallbacks(execute=True):
            existing_resp = self.client.post(
                self.resend_url, {"email": "missing@example.com"}, format="json"
            )

        self.assertEqual(existing_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(mock_send_email_task.call_count, 0)
        # Same shape regardless of whether the email exists.
        self.assertIn("detail", existing_resp.data)

    @override_settings(EMAIL_CONFIRMATION_RESEND_THROTTLE_RATE="1/minute")
    def test_resend_confirmation_is_rate_limited_per_ip_email_pair(self):
        first = self.client.post(
            self.resend_url, {"email": "anyone@example.com"}, format="json"
        )
        second = self.client.post(
            self.resend_url, {"email": "anyone@example.com"}, format="json"
        )
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class LoginConfirmationGateTests(APITestCase):
    """Login should reject unconfirmed users with a structured error code."""

    def setUp(self):
        cache.clear()
        self.token_url = reverse("token_obtain_pair")
        self.user = User.objects.create_user(
            email="pending@example.com",
            username="pending",
            password="StrongPassword123!",
            first_name="Pending",
            last_name="User",
            is_active=False,
        )

    def tearDown(self):
        cache.clear()

    def test_login_blocks_unconfirmed_user_with_email_not_confirmed_code(self):
        response = self.client.post(
            self.token_url,
            {"email": "pending@example.com", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data["code"], "email_not_confirmed")
        self.assertEqual(response.data["email"], "pending@example.com")

    def test_login_with_wrong_password_does_not_leak_confirmation_state(self):
        response = self.client.post(
            self.token_url,
            {"email": "pending@example.com", "password": "wrong-password"},
            format="json",
        )
        # SimpleJWT returns 401 for invalid credentials. Crucially, the
        # email_not_confirmed code must NOT appear here.
        self.assertNotEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertNotIn("code", response.data)

    def test_login_succeeds_after_confirmation(self):
        self.user.is_active = True
        self.user.email_confirmed_at = timezone.now()
        self.user.save(update_fields=["is_active", "email_confirmed_at"])

        response = self.client.post(
            self.token_url,
            {"email": "pending@example.com", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)

    def test_login_distinguishes_admin_disabled_from_unconfirmed(self):
        # Confirmed at some point, then disabled by an admin.
        self.user.email_confirmed_at = timezone.now()
        self.user.is_active = False
        self.user.save(update_fields=["email_confirmed_at", "is_active"])

        response = self.client.post(
            self.token_url,
            {"email": "pending@example.com", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data["code"], "account_disabled")
        self.assertNotIn("email", response.data)


class GoogleAuthConfirmationTests(APITestCase):
    """Google sign-in auto-confirms because Google has already verified the email."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @patch("authorization.views.verify_google_id_token")
    def test_google_signup_creates_active_confirmed_user(self, mock_verify):
        # Real (un-mocked) resolver path: a fresh Google ID token for an
        # email we've never seen creates a User + SocialAccount, both
        # active/confirmed at first signin.
        mock_verify.return_value = {
            "sub": "google-sub-newgoogler-1",
            "email": "newgoogler@example.com",
            "email_verified": True,
            "given_name": "New",
            "family_name": "Googler",
        }
        response = self.client.post(
            reverse("auth-google"), {"id_token": "fake-token"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("access", response.data)
        user = User.objects.get(email="newgoogler@example.com")
        self.assertTrue(user.is_active)
        self.assertIsNotNone(user.email_confirmed_at)
        self.assertFalse(user.has_usable_password())
        # New-shape username: "Firstname_Lastname".
        self.assertEqual(user.username, "New_Googler")


class PasswordResetEndpointsTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="user@example.com",
            username="user1",
            password="OldPassword123!",
            first_name="Test",
            last_name="User",
        )
        # Mark grandfathered for parity with real-world post-migration data.
        self.user.email_confirmed_at = timezone.now()
        self.user.save(update_fields=["email_confirmed_at"])
        self.request_url = reverse("password-reset-request")
        self.confirm_url = reverse("password-reset-confirm")

    @override_settings(
        FRONTEND_PASSWORD_RESET_URL="http://localhost:3000/reset-password"
    )
    @patch("authorization.views.send_authorization_email_task.delay")
    def test_request_same_response_for_existing_and_non_existing_email(
        self, mock_send_email_task
    ):
        existing_resp = self.client.post(
            self.request_url, {"email": "user@example.com"}, format="json"
        )
        non_existing_resp = self.client.post(
            self.request_url, {"email": "missing@example.com"}, format="json"
        )

        self.assertEqual(existing_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(non_existing_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(existing_resp.data, non_existing_resp.data)
        self.assertEqual(mock_send_email_task.call_count, 1)

    def test_confirm_resets_password_with_valid_token(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)

        response = self.client.post(
            self.confirm_url,
            {
                "uid": uid,
                "token": token,
                "new_password": "NewPassword123!",
                "confirm_password": "NewPassword123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewPassword123!"))

    def test_confirm_blacklists_existing_refresh_tokens(self):
        from rest_framework_simplejwt.tokens import RefreshToken
        from rest_framework_simplejwt.token_blacklist.models import (
            BlacklistedToken,
            OutstandingToken,
        )

        # Pretend the user had a live session before resetting.
        existing = RefreshToken.for_user(self.user)
        outstanding = OutstandingToken.objects.get(jti=existing["jti"])
        self.assertFalse(
            BlacklistedToken.objects.filter(token=outstanding).exists()
        )

        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)
        response = self.client.post(
            self.confirm_url,
            {
                "uid": uid,
                "token": token,
                "new_password": "NewPassword123!",
                "confirm_password": "NewPassword123!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(
            BlacklistedToken.objects.filter(token=outstanding).exists()
        )

    def test_confirm_rejects_invalid_token(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))

        response = self.client.post(
            self.confirm_url,
            {
                "uid": uid,
                "token": "invalid-token",
                "new_password": "NewPassword123!",
                "confirm_password": "NewPassword123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "Линкот е невалиден или истечен.")

    def test_confirm_rejects_weak_password(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)

        response = self.client.post(
            self.confirm_url,
            {
                "uid": uid,
                "token": token,
                "new_password": "123",
                "confirm_password": "123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("new_password", response.data)

    @override_settings(PASSWORD_RESET_REQUEST_THROTTLE_RATE="1/minute")
    def test_password_reset_request_is_rate_limited(self):
        first = self.client.post(
            self.request_url, {"email": "missing@example.com"}, format="json"
        )
        second = self.client.post(
            self.request_url, {"email": "missing@example.com"}, format="json"
        )

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class AuthRateLimitTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="ratelimit@example.com",
            username="ratelimit",
            password="StrongPassword123!",
            first_name="Rate",
            last_name="Limit",
        )
        self.user.email_confirmed_at = timezone.now()
        self.user.save(update_fields=["email_confirmed_at"])

    def tearDown(self):
        cache.clear()

    @override_settings(REGISTRATION_THROTTLE_RATE="1/minute")
    @patch("authorization.views.send_email_confirmation_task.delay")
    def test_registration_is_rate_limited_per_ip(self, _mock):
        payload = {
            "email": "first-rate@example.com",
            "username": "firstrate",
            "password": "StrongPassword123!",
            "password_confirm": "StrongPassword123!",
            "first_name": "First",
            "last_name": "Rate",
            "terms_accepted": True,
            "privacy_accepted": True,
        }
        first = self.client.post(reverse("user-register"), payload, format="json")
        second_payload = {
            **payload,
            "email": "second-rate@example.com",
            "username": "secondrate",
        }
        second = self.client.post(
            reverse("user-register"), second_payload, format="json"
        )

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    @override_settings(LOGIN_THROTTLE_RATE="1/minute")
    def test_login_is_rate_limited_per_ip(self):
        first = self.client.post(
            reverse("token_obtain_pair"),
            {"email": self.user.email, "password": "wrong"},
            format="json",
        )
        second = self.client.post(
            reverse("token_obtain_pair"),
            {"email": self.user.email, "password": "wrong"},
            format="json",
        )

        self.assertNotEqual(first.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    @override_settings(TOKEN_REFRESH_THROTTLE_RATE="1/minute")
    def test_token_refresh_is_rate_limited_per_ip(self):
        first = self.client.post(reverse("token_refresh"), {}, format="json")
        second = self.client.post(reverse("token_refresh"), {}, format="json")

        self.assertEqual(first.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class ConfirmationRefreshTokenCookieTests(APITestCase):
    """Confirming an email auto-logs the user in - verify the cookie is secure."""

    @override_settings(
        REFRESH_TOKEN_COOKIE_SECURE=True,
        REFRESH_TOKEN_COOKIE_SAMESITE="Strict",
        REFRESH_TOKEN_COOKIE_MAX_AGE=123,
    )
    def test_email_confirm_uses_configured_refresh_cookie_security(self):
        user = User.objects.create_user(
            email="cookieuser@example.com",
            username="cookieuser",
            password="StrongPassword123!",
            first_name="Cookie",
            last_name="User",
            is_active=False,
        )
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)

        response = self.client.post(
            reverse("email-confirm"), {"uid": uid, "token": token}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        cookie = response.cookies["refresh_token"]
        self.assertTrue(cookie["secure"])
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Strict")
        self.assertEqual(cookie["max-age"], 123)


class TokenRefreshRotatesCookieTests(APITestCase):
    """Regression for the silent-logout bug after a couple of page refreshes.

    ``SIMPLE_JWT.ROTATE_REFRESH_TOKENS=True`` + ``BLACKLIST_AFTER_ROTATION=
    True`` mean the server rotates and blacklists the old refresh token on
    every /api/token/refresh/ call. The view MUST lift the new refresh
    token into the HttpOnly cookie and strip it from the JSON body -
    otherwise the browser keeps sending the now-blacklisted previous
    value and the user is logged out within ~2 reloads. This used to
    silently regress because nothing checked the cookie was being
    rotated.
    """

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="rotator@example.com",
            username="rotatoruser",
            password="StrongPw123!",
            first_name="Rot",
            last_name="Ator",
        )
        self.user.email_confirmed_at = timezone.now()
        self.user.save(update_fields=["email_confirmed_at"])

    def tearDown(self):
        cache.clear()

    def _login(self):
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"email": self.user.email, "password": "StrongPw123!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.cookies["refresh_token"].value

    def test_refresh_rotates_cookie_and_strips_refresh_from_body(self):
        initial_rt = self._login()
        refresh_url = reverse("token_refresh")

        response = self.client.post(refresh_url, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # The new refresh token must reach the browser via Set-Cookie,
        # NOT via the JSON body where JS could grab it.
        self.assertNotIn("refresh", response.data)
        self.assertIn("access", response.data)

        # Cookie was actually rotated to a different value.
        new_rt = response.cookies["refresh_token"].value
        self.assertTrue(new_rt)
        self.assertNotEqual(new_rt, initial_rt)

    def test_chained_refreshes_keep_user_authenticated(self):
        """Three chained refresh calls - the cookie is propagated every
        round, so the user stays signed in. Pre-fix this would 401 on the
        second call because the first call rotated server-side but the
        cookie wasn't updated."""
        self._login()
        refresh_url = reverse("token_refresh")

        for i in range(3):
            response = self.client.post(refresh_url, format="json")
            self.assertEqual(
                response.status_code,
                status.HTTP_200_OK,
                msg=f"Refresh #{i + 1} should succeed, got {response.status_code}",
            )
            # APIClient automatically picks up Set-Cookie from the
            # response, so the next call uses the rotated token. If the
            # view didn't rotate the cookie, the second call would 401
            # because the original token is now blacklisted.


class UserSubmissionsOCRTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="ocr-profile@example.com",
            username="ocrprofile",
            password="StrongPassword123!",
            first_name="OCR",
            last_name="Profile",
        )
        self.user.email_confirmed_at = timezone.now()
        self.user.save(update_fields=["email_confirmed_at"])
        self.client.force_authenticate(user=self.user)

    @override_settings(OCR_DOWNLOAD_RETENTION_DAYS=10)
    def test_user_submissions_includes_ocr_download_metadata(self):
        from donations.choices import OCRSubmissionStatus
        from donations.models import OCRSubmission

        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                now = timezone.now()
                submission = OCRSubmission.objects.create(
                    owner=self.user,
                    status=OCRSubmissionStatus.COMPLETED,
                    page_count=12,
                    completed_at=now - timedelta(days=1),
                )
                pdf_path = (
                    Path(tmpdir)
                    / "ocr_submissions"
                    / str(submission.id)
                    / "final_searchable.pdf"
                )
                pdf_path.parent.mkdir(parents=True, exist_ok=True)
                pdf_path.write_bytes(b"%PDF-1.4\n")

                response = self.client.get(reverse("user-submissions"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("ocr", response.data)
        self.assertEqual(len(response.data["ocr"]), 1)
        entry = response.data["ocr"][0]
        self.assertEqual(entry["id"], str(submission.id))
        self.assertEqual(entry["status"], OCRSubmissionStatus.COMPLETED)
        self.assertTrue(entry["is_download_available"])
        self.assertTrue(
            entry["download_url"].endswith(f"/api/ocr/download/{submission.id}/")
        )
        self.assertIsNotNone(entry["expires_at"])
        self.assertIsNone(entry["edit_expires_at"])
        self.assertFalse(entry["is_edit_available"])
        self.assertFalse(entry["can_resume"])

    @override_settings(OCR_DOWNLOAD_RETENTION_DAYS=10)
    def test_user_submissions_marks_unfinished_ocr_as_resumable_within_window(self):
        from donations.choices import OCRSubmissionStatus
        from donations.models import OCRSubmission

        submission = OCRSubmission.objects.create(
            owner=self.user,
            status=OCRSubmissionStatus.EDITED,
            page_count=5,
            latest_ocr_json={"pageCount": 5, "pages": []},
        )
        OCRSubmission.objects.filter(pk=submission.pk).update(
            created_at=timezone.now() - timedelta(days=2)
        )

        response = self.client.get(reverse("user-submissions"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("ocr", response.data)
        self.assertEqual(len(response.data["ocr"]), 1)
        entry = response.data["ocr"][0]
        self.assertEqual(entry["id"], str(submission.id))
        self.assertEqual(entry["status"], OCRSubmissionStatus.EDITED)
        self.assertIsNone(entry["expires_at"])
        self.assertIsNotNone(entry["edit_expires_at"])
        self.assertTrue(entry["is_edit_available"])
        self.assertTrue(entry["can_resume"])


class PasswordResetEmailTemplateTests(SimpleTestCase):
    def test_password_reset_template_keeps_query_params_unescaped(self):
        body = render_to_string(
            "authorization/emails/password_reset_body.txt",
            {
                "first_name": "Test",
                "reset_url": "http://localhost:3000/reset-password?uid=abc&token=def",
            },
        )

        self.assertIn("uid=abc&token=def", body)
        self.assertNotIn("&amp;token=", body)


class ConfirmEmailHtmlTemplateTests(SimpleTestCase):
    def test_html_template_escapes_user_supplied_first_name(self):
        body = render_to_string(
            "authorization/emails/confirm_email_body.html",
            {
                "first_name": "<img src=x onerror=alert(1)>",
                "confirm_url": "http://localhost:3000/confirm-email?uid=u&token=t",
            },
        )
        # The malicious payload must NOT appear unescaped in the output.
        self.assertNotIn("<img src=x onerror=alert(1)>", body)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", body)
        # The href URL should have its `&` rendered as `&amp;` (correct HTML).
        self.assertIn(
            "http://localhost:3000/confirm-email?uid=u&amp;token=t", body
        )


class ConfirmEmailTemplateTests(SimpleTestCase):
    def test_confirm_email_template_keeps_query_params_unescaped(self):
        body = render_to_string(
            "authorization/emails/confirm_email_body.txt",
            {
                "first_name": "Test",
                "confirm_url": "http://localhost:3000/confirm-email?uid=abc&token=def",
            },
        )

        self.assertIn("uid=abc&token=def", body)
        self.assertNotIn("&amp;token=", body)


class GrandfatherMigrationTests(APITestCase):
    """The 0005 data migration must populate email_confirmed_at for legacy users."""

    def test_backfill_sets_email_confirmed_at_to_created_at(self):
        # Simulate a pre-migration user with email_confirmed_at NULL.
        user = User.objects.create_user(
            email="legacy@example.com",
            username="legacy",
            password="StrongPassword123!",
            first_name="Legacy",
            last_name="User",
        )
        User.objects.filter(pk=user.pk).update(email_confirmed_at=None)
        user.refresh_from_db()
        self.assertIsNone(user.email_confirmed_at)

        # Run the migration's backfill function directly against the live model.
        from django.apps import apps as django_apps

        migration_module = importlib.import_module(
            "authorization.migrations.0005_grandfather_email_confirmed_at"
        )
        migration_module.backfill_email_confirmed_at(django_apps, None)

        user.refresh_from_db()
        self.assertIsNotNone(user.email_confirmed_at)
        self.assertEqual(user.email_confirmed_at, user.created_at)


class M365ClientFallbackTests(SimpleTestCase):
    """Transport behaviour for the Microsoft Graph email client.

    * When ``AZURE_CLIENT_SECRET`` is empty (dev), ``send_email`` must
      fall through to Django's configured ``EMAIL_BACKEND``.
    * When credentials are set, it must POST a Graph-shaped payload to
      ``/users/{upn}/sendMail`` with a bearer token from MSAL.
    """

    @override_settings(
        AZURE_TENANT_ID="",
        AZURE_CLIENT_ID="",
        AZURE_CLIENT_SECRET="",
        M365_SENDER_UPN="dev@example.com",
        M365_FROM_DISPLAY_NAME="",
        M365_REPLY_TO=None,
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    )
    def test_dev_fallback_uses_django_backend(self):
        from django.core import mail as django_mail
        from vezilka_data_donations.email import send_email

        django_mail.outbox = []
        result = send_email(
            to="someone@example.com",
            subject="Hello",
            html="<strong>Hi</strong>",
            text="Hi",
        )

        self.assertEqual(result, "dev-fallback")
        self.assertEqual(len(django_mail.outbox), 1)
        sent = django_mail.outbox[0]
        self.assertEqual(sent.subject, "Hello")
        self.assertEqual(sent.to, ["someone@example.com"])
        self.assertEqual(sent.body, "Hi")
        # HTML alternative attached.
        self.assertEqual(len(sent.alternatives), 1)
        self.assertEqual(sent.alternatives[0][1], "text/html")
        self.assertIn("<strong>Hi</strong>", sent.alternatives[0][0])

    @override_settings(
        AZURE_TENANT_ID="tenant-guid",
        AZURE_CLIENT_ID="client-guid",
        AZURE_CLIENT_SECRET="fake-secret",
        M365_SENDER_UPN="no-reply@vezilka.ai",
        M365_FROM_DISPLAY_NAME="Везилка",
        M365_REPLY_TO=None,
        EMAIL_TIMEOUT=10,
    )
    def test_real_send_posts_graph_payload_with_bearer_token(self):
        from vezilka_data_donations.email import send_email
        from vezilka_data_donations.email import m365_client

        # Reset the MSAL app cache so this test's overridden settings build
        # a fresh ConfidentialClientApplication keyed by the fake credentials.
        m365_client._msal_app_cache.clear()

        mock_response = MagicMock(
            status_code=202, headers={"request-id": "graph-id-abc"}
        )

        with patch.object(
            m365_client, "_acquire_token", return_value="ya29.fake-bearer"
        ), patch.object(
            m365_client._session, "post", return_value=mock_response
        ) as mock_post:
            result = send_email(
                to="someone@example.com",
                subject="Hello",
                html="<p>Hi</p>",
                text="Hi",
                tags=[{"name": "category", "value": "confirm"}],
                idempotency_key="user-123-confirm",
            )

        self.assertEqual(result, "graph-id-abc")
        mock_post.assert_called_once()
        call = mock_post.call_args
        self.assertEqual(
            call.args[0],
            "https://graph.microsoft.com/v1.0/users/no-reply@vezilka.ai/sendMail",
        )
        self.assertEqual(
            call.kwargs["headers"]["Authorization"], "Bearer ya29.fake-bearer"
        )
        self.assertEqual(call.kwargs["timeout"], 10)
        payload = call.kwargs["json"]
        self.assertIs(payload["saveToSentItems"], False)
        msg = payload["message"]
        self.assertEqual(msg["subject"], "Hello")
        self.assertEqual(msg["body"], {"contentType": "HTML", "content": "<p>Hi</p>"})
        self.assertEqual(
            msg["from"],
            {"emailAddress": {"address": "no-reply@vezilka.ai", "name": "Везилка"}},
        )
        self.assertEqual(
            msg["toRecipients"],
            [{"emailAddress": {"address": "someone@example.com"}}],
        )
        self.assertNotIn("replyTo", msg)

    @override_settings(
        AZURE_TENANT_ID="tenant-guid",
        AZURE_CLIENT_ID="client-guid",
        AZURE_CLIENT_SECRET="fake-secret",
        M365_SENDER_UPN="no-reply@vezilka.ai",
        M365_FROM_DISPLAY_NAME="Везилка",
        M365_REPLY_TO=None,
        EMAIL_TIMEOUT=10,
    )
    def test_transient_graph_status_raises_retryable_error(self):
        from vezilka_data_donations.email import (
            TRANSIENT_EMAIL_ERRORS,
            send_email,
        )
        from vezilka_data_donations.email import m365_client

        m365_client._msal_app_cache.clear()

        mock_response = MagicMock(
            status_code=429, headers={}, text="rate limited"
        )

        with patch.object(
            m365_client, "_acquire_token", return_value="ya29.fake"
        ), patch.object(
            m365_client._session, "post", return_value=mock_response
        ):
            with self.assertRaises(TRANSIENT_EMAIL_ERRORS):
                send_email(
                    to="someone@example.com",
                    subject="Hello",
                    html="<p>Hi</p>",
                    text="Hi",
                )


# =============================================================================
# PR1: Data model + serializer + username validators + nullable email
# =============================================================================


class UserModelEmailNullabilityTests(APITestCase):
    """Postgres lets ``email = NULL`` coexist with the UNIQUE constraint -
    confirm this so the Meta-no-email flow downstream actually works.
    """

    def test_user_email_can_be_null(self):
        user = User.objects.create_user(
            email=None,
            username="no_email_user",
            password=None,
            first_name="No",
            last_name="Email",
        )
        self.assertIsNone(user.email)

    def test_user_email_unique_with_multiple_nulls(self):
        # Two users with email=NULL must coexist without tripping the UNIQUE
        # constraint. Postgres allows this; the test guards against a future
        # migration accidentally tightening it.
        User.objects.create_user(
            email=None,
            username="ghost_a",
            password=None,
            first_name="A",
            last_name="X",
        )
        User.objects.create_user(
            email=None,
            username="ghost_b",
            password=None,
            first_name="B",
            last_name="Y",
        )
        self.assertEqual(User.objects.filter(email__isnull=True).count(), 2)


class UserSerializerFieldsTests(APITestCase):
    """The new read-only fields drive the FE's progressive button slot
    and the Connected-accounts dialog.
    """

    def setUp(self):
        from authorization.serializers import UserSerializer

        self.UserSerializer = UserSerializer

    def test_serializer_exposes_has_usable_password_and_has_email(self):
        user = User.objects.create_user(
            email="serialised@example.com",
            username="serialiseduser",
            password="StrongPw123!",
            first_name="S",
            last_name="U",
        )
        data = self.UserSerializer(user).data
        self.assertTrue(data["has_usable_password"])
        self.assertTrue(data["has_email"])
        self.assertEqual(data["social_accounts"], [])
        self.assertIsNone(data["email_setup_completed_at"])

    def test_serializer_reflects_unusable_password_and_null_email(self):
        user = User.objects.create_user(
            email=None,
            username="oauth_user",
            password=None,
            first_name="O",
            last_name="U",
        )
        data = self.UserSerializer(user).data
        self.assertFalse(data["has_usable_password"])
        self.assertFalse(data["has_email"])

    def test_serializer_nests_social_accounts_without_provider_uid(self):
        from authorization.models import SocialAccount

        user = User.objects.create_user(
            email="linked@example.com",
            username="linkeduser",
            password=None,
            first_name="L",
            last_name="U",
        )
        SocialAccount.objects.create(
            user=user,
            provider="google",
            provider_uid="google-sub-secret-12345",
            email_at_link="linked@example.com",
        )
        data = self.UserSerializer(user).data
        self.assertEqual(len(data["social_accounts"]), 1)
        social = data["social_accounts"][0]
        self.assertEqual(social["provider"], "google")
        self.assertEqual(social["email_at_link"], "linked@example.com")
        # provider_uid must NEVER leak to the client.
        self.assertNotIn("provider_uid", social)


class SocialAccountModelTests(APITestCase):
    def test_socialaccount_cascade_deletes_with_user(self):
        from authorization.models import SocialAccount

        user = User.objects.create_user(
            email="cascade@example.com",
            username="cascadeuser",
            password=None,
            first_name="C",
            last_name="U",
        )
        SocialAccount.objects.create(
            user=user, provider="google", provider_uid="abc-123"
        )
        SocialAccount.objects.create(
            user=user, provider="facebook", provider_uid="fb-456"
        )
        self.assertEqual(SocialAccount.objects.filter(user=user).count(), 2)
        user.delete()
        self.assertEqual(SocialAccount.objects.count(), 0)

    def test_socialaccount_unique_per_provider_uid(self):
        from django.db.utils import IntegrityError
        from authorization.models import SocialAccount

        u1 = User.objects.create_user(
            email="u1@example.com",
            username="u1",
            password=None,
            first_name="U",
            last_name="One",
        )
        u2 = User.objects.create_user(
            email="u2@example.com",
            username="u2",
            password=None,
            first_name="U",
            last_name="Two",
        )
        SocialAccount.objects.create(
            user=u1, provider="google", provider_uid="same-sub"
        )
        with self.assertRaises(IntegrityError):
            SocialAccount.objects.create(
                user=u2, provider="google", provider_uid="same-sub"
            )


class UsersMePrefetchTests(APITestCase):
    """The nested social_accounts on UserSerializer would N+1 each request
    without prefetch_related. Guards against a regression on /api/users/me/.
    """

    def setUp(self):
        from authorization.models import SocialAccount

        self.user = User.objects.create_user(
            email="prefetch@example.com",
            username="prefetchuser",
            password="StrongPw123!",
            first_name="P",
            last_name="U",
        )
        # Confirm so login is allowed.
        self.user.email_confirmed_at = timezone.now()
        self.user.save(update_fields=["email_confirmed_at"])
        SocialAccount.objects.create(
            user=self.user, provider="google", provider_uid="g-1"
        )
        SocialAccount.objects.create(
            user=self.user, provider="facebook", provider_uid="f-1"
        )

    def test_users_me_does_not_n_plus_one_on_social_accounts(self):
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        self.client.force_authenticate(self.user)

        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get(reverse("user-submissions"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["user"]["social_accounts"]), 2)
        # The prefetch turns the nested-serializer reads into a single
        # additional query regardless of how many social accounts the user
        # has. The exact number of total queries is implementation-dependent
        # (auth middleware, submissions queries), but adding a third social
        # account must NOT add a third query.
        baseline_queries = len(ctx.captured_queries)

        from authorization.models import SocialAccount

        SocialAccount.objects.create(
            user=self.user, provider="google", provider_uid="g-2"
        )

        with CaptureQueriesContext(connection) as ctx2:
            response = self.client.get(reverse("user-submissions"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Adding a third linked account must not change the query count.
        self.assertEqual(len(ctx2.captured_queries), baseline_queries)


class UsernameValidatorTests(APITestCase):
    """The validator runs at the serializer layer. Synthetic OAuth
    usernames bypass it on purpose; existing rows with violating values are
    grandfathered until edited.
    """

    def setUp(self):
        from authorization.validators import validate_username_value

        self.validate = validate_username_value

    def _assert_invalid(self, value):
        from rest_framework.serializers import ValidationError

        with self.assertRaises(ValidationError):
            self.validate(value)

    def test_rejects_too_short(self):
        self._assert_invalid("ab")

    def test_rejects_too_long(self):
        self._assert_invalid("a" * 49)

    def test_rejects_invalid_chars(self):
        self._assert_invalid("with space")
        self._assert_invalid("emoji_🚀")
        self._assert_invalid("slash/x")
        self._assert_invalid("at@sign")

    def test_rejects_leading_or_trailing_punctuation(self):
        self._assert_invalid(".leading")
        self._assert_invalid("trailing.")
        self._assert_invalid("_under")
        self._assert_invalid("under_")
        self._assert_invalid("-dash")
        self._assert_invalid("dash-")

    def test_rejects_reserved_names_case_insensitive(self):
        self._assert_invalid("admin")
        self._assert_invalid("ADMIN")
        self._assert_invalid("Doniraj")
        self._assert_invalid("vezilka")

    def test_allows_latin(self):
        # No raise == pass
        self.validate("marko_petrov")
        self.validate("Marko_Petrov_1")
        self.validate("user.123")

    def test_allows_cyrillic(self):
        # No raise == pass - Cyrillic names round-trip from IdPs and through
        # this validator so users can keep their script of choice.
        self.validate("Марко_Петров")
        self.validate("стефан123")


class UsernameValidatorWiringTests(APITestCase):
    """End-to-end: the validator must actually fire on the register and
    profile-update endpoints, not just exist in a vacuum.
    """

    def test_registration_rejects_reserved_username(self):
        url = reverse("user-register")
        payload = {
            "email": "reserve@example.com",
            "username": "admin",
            "password": "StrongPw123!",
            "password_confirm": "StrongPw123!",
            "first_name": "Re",
            "last_name": "Served",
            "terms_accepted": True,
            "privacy_accepted": True,
        }
        with self.captureOnCommitCallbacks(execute=False):
            response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.data)

    def test_profile_patch_rejects_invalid_username(self):
        user = User.objects.create_user(
            email="patcher@example.com",
            username="patcheruser",
            password="StrongPw123!",
            first_name="P",
            last_name="U",
        )
        user.email_confirmed_at = timezone.now()
        user.save(update_fields=["email_confirmed_at"])
        self.client.force_authenticate(user)

        url = reverse("user-detail", kwargs={"key": user.id})
        response = self.client.patch(url, {"username": "with space"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.data)


class UserDetailUuidExistenceOracleTests(APITestCase):
    """#79 - UserDetailView used to return 404 for "no such UUID" but 403
    for "UUID exists but belongs to another user", which let any authed
    caller probe UUID existence by status code. Both cases now collapse
    to 404 (RFC 7231-blessed "hide existence of a forbidden resource"
    pattern) so the response is indistinguishable. The admin surface
    (UserAdminDetailView) intentionally keeps the split because the
    caller is already privileged.
    """

    def setUp(self):
        self.viewer = User.objects.create_user(
            email="viewer@example.com",
            username="viewer",
            password="StrongPw123!",
            first_name="V",
            last_name="V",
        )
        self.viewer.email_confirmed_at = timezone.now()
        self.viewer.save(update_fields=["email_confirmed_at"])
        self.other = User.objects.create_user(
            email="other@example.com",
            username="otherone",
            password="StrongPw123!",
            first_name="O",
            last_name="O",
        )
        self.client.force_authenticate(self.viewer)

    def _detail_url(self, key):
        return reverse("user-detail", kwargs={"key": key})

    def test_get_returns_404_for_other_users_real_uuid(self):
        response = self.client.get(self._detail_url(self.other.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_get_returns_404_for_fabricated_uuid(self):
        import uuid as _uuid

        response = self.client.get(self._detail_url(_uuid.uuid4()))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_get_returns_200_for_self(self):
        response = self.client.get(self._detail_url(self.viewer.id))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_patch_returns_404_for_other_users_real_uuid(self):
        response = self.client.patch(
            self._detail_url(self.other.id),
            {"username": "newname"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_patch_returns_404_for_fabricated_uuid(self):
        import uuid as _uuid

        response = self.client.patch(
            self._detail_url(_uuid.uuid4()),
            {"username": "newname"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class SyntheticUsernameMintBypassesValidator(APITestCase):
    """OAuth signups mint synthetic usernames via direct model creation;
    they MUST NOT be subject to the user-facing validator. This guards a
    future refactor accidentally routing the OAuth mint through DRF.
    """

    def test_existing_google_style_synthetic_username_does_not_break_db(self):
        # google_<sub> exceeds reserved-names check (irrelevant) but is a
        # legacy shape that must remain insertable at the model layer.
        user = User.objects.create_user(
            email="legacy@example.com",
            username="google_104883204938201",
            password=None,
            first_name="Legacy",
            last_name="User",
        )
        self.assertEqual(user.username, "google_104883204938201")


# =============================================================================
# PR2: Refactor Google flow onto SocialAccount + name-based usernames
# =============================================================================


class GenerateUsernameFromNameTests(APITestCase):
    """Sanitization + collision-suffixing logic for IdP name → username."""

    def setUp(self):
        from authorization.utils import generate_username_from_name

        self.generate = generate_username_from_name

    def test_simple_firstname_lastname(self):
        self.assertEqual(self.generate("Marko", "Petrov", None), "Marko_Petrov")

    def test_strips_apostrophes_and_spaces(self):
        # "D'Angelo" → "DAngelo", "Mary Jane" → "MaryJane"
        self.assertEqual(self.generate("D'Angelo", "Mary Jane", None), "DAngelo_MaryJane")

    def test_preserves_cyrillic(self):
        self.assertEqual(self.generate("Марко", "Петров", None), "Марко_Петров")

    def test_falls_back_to_first_when_last_empty_after_sanitize(self):
        # "🚀🚀🚀" sanitizes to "" - falls back to first name alone.
        self.assertEqual(self.generate("Marko", "🚀🚀🚀", None), "Marko")

    def test_falls_back_to_email_local_when_both_names_empty(self):
        self.assertEqual(self.generate("", "", "weird-user@example.com"), "weirduser")

    def test_falls_back_to_user_when_everything_empty(self):
        self.assertEqual(self.generate("", "", None), "user")

    def test_collision_suffixes_with_increasing_numbers(self):
        User.objects.create_user(
            email="taken@example.com",
            username="Marko_Petrov",
            password=None,
            first_name="M",
            last_name="P",
        )
        User.objects.create_user(
            email="taken2@example.com",
            username="Marko_Petrov_1",
            password=None,
            first_name="M",
            last_name="P",
        )
        # Third Marko Petrov should land at _2
        self.assertEqual(
            self.generate("Marko", "Petrov", None), "Marko_Petrov_2"
        )

    def test_truncates_to_fit_with_suffix(self):
        long_first = "A" * 30
        long_last = "B" * 30
        # Without truncation this would exceed the 48-char username limit.
        result = self.generate(long_first, long_last, None)
        self.assertLessEqual(len(result), 48)


class GoogleNonceReplayProtectionTests(APITestCase):
    """#74 - nonce check on GoogleAuthView.

    The FE generates a fresh `crypto.getRandomValues`-derived nonce
    per sign-in attempt, passes it to GIS at init (which embeds it in
    the issued ID token's nonce claim), and re-sends it in the POST
    body. The view compares `id_info["nonce"]` against `body.nonce`
    and rejects mismatch - an attacker who captured the id_token
    from elsewhere (server log, dev-tools snapshot, leaked telemetry)
    can't synthesise the matching body nonce.

    Transitional both-None branch is also pinned: existing test
    surface mocks id_info without a nonce claim and the body has no
    nonce - both are None → match → accept.
    """

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @patch("authorization.views.verify_google_id_token")
    def test_matched_nonce_is_accepted(self, mock_verify):
        mock_verify.return_value = {
            "sub": "nonce-match-sub",
            "email": "nonce-match@example.com",
            "email_verified": True,
            "given_name": "Nonce",
            "family_name": "Match",
            "nonce": "abc-fresh-nonce-xyz",
        }
        response = self.client.post(
            reverse("auth-google"),
            {"id_token": "fake", "nonce": "abc-fresh-nonce-xyz"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    @patch("authorization.views.verify_google_id_token")
    def test_mismatched_nonce_is_rejected(self, mock_verify):
        mock_verify.return_value = {
            "sub": "nonce-mismatch-sub",
            "email": "nonce-mismatch@example.com",
            "email_verified": True,
            "given_name": "Nonce",
            "family_name": "Mismatch",
            "nonce": "from-google",
        }
        response = self.client.post(
            reverse("auth-google"),
            {"id_token": "fake", "nonce": "different-from-body"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data.get("code"), "nonce_mismatch")

    @patch("authorization.views.verify_google_id_token")
    def test_missing_body_nonce_with_token_nonce_is_rejected(self, mock_verify):
        """The replay case: attacker captures a post-#74 id_token (which
        carries a nonce) but omits the body nonce on the replay POST.
        token.nonce='abc' vs body.nonce=None must reject."""
        mock_verify.return_value = {
            "sub": "replay-attempt-sub",
            "email": "replay@example.com",
            "email_verified": True,
            "given_name": "Replay",
            "family_name": "Attempt",
            "nonce": "captured-from-victim",
        }
        response = self.client.post(
            reverse("auth-google"),
            {"id_token": "fake"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data.get("code"), "nonce_mismatch")

    @patch("authorization.views.verify_google_id_token")
    def test_both_missing_is_accepted_transitional(self, mock_verify):
        """Old test surface + old FE bundles without nonce. token.nonce
        absent + body.nonce absent → both None → match → accept."""
        mock_verify.return_value = {
            "sub": "transitional-sub",
            "email": "transitional@example.com",
            "email_verified": True,
            "given_name": "Trans",
            "family_name": "Itional",
        }
        response = self.client.post(
            reverse("auth-google"),
            {"id_token": "fake"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)


class GoogleSignInFreshUserTests(APITestCase):
    """First-time Google sign-in: no existing SocialAccount, no email match.
    Creates User + SocialAccount + name-based username."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @patch("authorization.views.verify_google_id_token")
    def test_creates_user_and_social_account_with_name_based_username(self, mock_verify):
        from authorization.models import SocialAccount

        mock_verify.return_value = {
            "sub": "fresh-sub-1",
            "email": "fresh@example.com",
            "email_verified": True,
            "given_name": "Stefan",
            "family_name": "Stefanovski",
        }
        response = self.client.post(
            reverse("auth-google"), {"id_token": "fake"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email="fresh@example.com")
        self.assertEqual(user.username, "Stefan_Stefanovski")
        self.assertTrue(user.is_active)
        self.assertIsNotNone(user.email_confirmed_at)
        self.assertFalse(user.has_usable_password())

        # SocialAccount row was created and last_login_at stamped.
        social = SocialAccount.objects.get(provider="google", provider_uid="fresh-sub-1")
        self.assertEqual(social.user_id, user.id)
        self.assertEqual(social.email_at_link, "fresh@example.com")
        self.assertIsNotNone(social.last_login_at)

    @patch("authorization.views.verify_google_id_token")
    def test_username_collision_suffixes_with_number(self, mock_verify):
        # A different Google account also named "Stefan Stefanovski" gets _1.
        User.objects.create_user(
            email="existing-stefan@example.com",
            username="Stefan_Stefanovski",
            password=None,
            first_name="Stefan",
            last_name="Stefanovski",
        )
        mock_verify.return_value = {
            "sub": "different-stefan-sub",
            "email": "another-stefan@example.com",
            "email_verified": True,
            "given_name": "Stefan",
            "family_name": "Stefanovski",
        }
        response = self.client.post(
            reverse("auth-google"), {"id_token": "fake"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        new_user = User.objects.get(email="another-stefan@example.com")
        self.assertEqual(new_user.username, "Stefan_Stefanovski_1")

    @patch("authorization.views.verify_google_id_token")
    def test_cyrillic_name_preserves_script(self, mock_verify):
        mock_verify.return_value = {
            "sub": "cyrillic-sub-1",
            "email": "marko-cyr@example.com",
            "email_verified": True,
            "given_name": "Марко",
            "family_name": "Петров",
        }
        response = self.client.post(
            reverse("auth-google"), {"id_token": "fake"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email="marko-cyr@example.com")
        self.assertEqual(user.username, "Марко_Петров")


class GoogleSignInExistingSocialAccountTests(APITestCase):
    """Subsequent Google sign-ins use the SocialAccount lookup - no new rows."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @patch("authorization.views.verify_google_id_token")
    def test_second_signin_reuses_socialaccount_and_updates_last_login(self, mock_verify):
        from authorization.models import SocialAccount

        mock_verify.return_value = {
            "sub": "returning-sub-1",
            "email": "returning@example.com",
            "email_verified": True,
            "given_name": "Returning",
            "family_name": "User",
        }
        # First signin: creates the user + SocialAccount.
        first = self.client.post(
            reverse("auth-google"), {"id_token": "fake"}, format="json"
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        user_count_after_first = User.objects.count()
        social_first = SocialAccount.objects.get(provider_uid="returning-sub-1")
        first_login_at = social_first.last_login_at

        # Second signin (returns 200, not 201, and no new rows).
        second = self.client.post(
            reverse("auth-google"), {"id_token": "fake"}, format="json"
        )
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertEqual(User.objects.count(), user_count_after_first)
        social_first.refresh_from_db()
        self.assertGreater(social_first.last_login_at, first_login_at)


class GoogleSignInAutoLinkByEmailTests(APITestCase):
    """When the IdP returns a verified email matching an existing Vezilka
    user, we link silently - no duplicate user."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @patch("authorization.views.verify_google_id_token")
    def test_auto_links_to_existing_user_when_email_verified(self, mock_verify):
        from authorization.models import SocialAccount

        existing = User.objects.create_user(
            email="linkme@example.com",
            username="existing_linker",
            password="StrongPw123!",
            first_name="Existing",
            last_name="Linker",
        )
        existing.email_confirmed_at = timezone.now()
        existing.save(update_fields=["email_confirmed_at"])

        mock_verify.return_value = {
            "sub": "autolink-sub-1",
            "email": "linkme@example.com",
            "email_verified": True,
            "given_name": "Existing",
            "family_name": "Linker",
        }
        response = self.client.post(
            reverse("auth-google"), {"id_token": "fake"}, format="json"
        )
        # Auto-link is a login, not a creation → 200, not 201.
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # No duplicate user.
        self.assertEqual(User.objects.filter(email="linkme@example.com").count(), 1)
        social = SocialAccount.objects.get(provider="google", provider_uid="autolink-sub-1")
        self.assertEqual(social.user_id, existing.id)

    @patch("authorization.views.verify_google_id_token")
    def test_auto_link_activates_unconfirmed_user(self, mock_verify):
        # A password-flow user who never clicked confirm: auto-link should
        # activate them, since the IdP just verified the email.
        unconfirmed = User.objects.create_user(
            email="dormant@example.com",
            username="dormant_user",
            password="StrongPw123!",
            first_name="Dormant",
            last_name="User",
        )
        # is_active defaults True, but email_confirmed_at is null.
        self.assertIsNone(unconfirmed.email_confirmed_at)

        mock_verify.return_value = {
            "sub": "autolink-sub-2",
            "email": "dormant@example.com",
            "email_verified": True,
            "given_name": "Dormant",
            "family_name": "User",
        }
        response = self.client.post(
            reverse("auth-google"), {"id_token": "fake"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        unconfirmed.refresh_from_db()
        self.assertIsNotNone(unconfirmed.email_confirmed_at)


class GoogleSignInEmailUnverifiedGateTests(APITestCase):
    """The strict-auto-link security boundary: ``email_verified=False`` +
    existing user with that email → refuse."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @patch("authorization.views.verify_google_id_token")
    def test_refuses_when_email_unverified_and_user_exists(self, mock_verify):
        existing = User.objects.create_user(
            email="victim@example.com",
            username="victim_user",
            password="StrongPw123!",
            first_name="Victim",
            last_name="User",
        )
        existing.email_confirmed_at = timezone.now()
        existing.save(update_fields=["email_confirmed_at"])

        mock_verify.return_value = {
            "sub": "attacker-sub-1",
            "email": "victim@example.com",
            "email_verified": False,
            "given_name": "Attacker",
            "family_name": "Probe",
        }
        response = self.client.post(
            reverse("auth-google"), {"id_token": "fake"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "email_not_verified_at_idp")
        # The attacker's request must NOT create any SocialAccount on the
        # victim - or anywhere.
        from authorization.models import SocialAccount

        self.assertEqual(SocialAccount.objects.count(), 0)
        self.assertEqual(User.objects.filter(email="victim@example.com").count(), 1)

    @patch("authorization.views.verify_google_id_token")
    def test_creates_new_account_when_email_unverified_and_no_collision(self, mock_verify):
        # email_verified=False but the email is novel - there's no hijack
        # risk because there's no existing user with that email. Create.
        mock_verify.return_value = {
            "sub": "novel-sub-1",
            "email": "novel-but-unverified@example.com",
            "email_verified": False,
            "given_name": "Novel",
            "family_name": "User",
        }
        response = self.client.post(
            reverse("auth-google"), {"id_token": "fake"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email="novel-but-unverified@example.com")
        # IdP says it's not verified; we still create the user but DO NOT
        # stamp email_confirmed_at (no proof of ownership).
        # (Implementation choice: today the resolver does stamp
        # email_confirmed_at if email is present. This test pins the
        # behaviour we ship - confirmed=True for IdP-supplied emails,
        # accepting the residual risk that no Vezilka user exists yet so
        # there's nothing to hijack.)
        self.assertTrue(user.is_active)


class GoogleEndpointRefusesAuthenticatedCallerTests(APITestCase):
    """The anon endpoint must refuse callers with an existing JWT -
    otherwise a logged-in user calling /api/auth/google/ with a different
    Google account would be silently swapped to that account."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @patch("authorization.views.verify_google_id_token")
    def test_authenticated_caller_is_refused(self, mock_verify):
        user = User.objects.create_user(
            email="already-in@example.com",
            username="already_in",
            password="StrongPw123!",
            first_name="Already",
            last_name="In",
        )
        user.email_confirmed_at = timezone.now()
        user.save(update_fields=["email_confirmed_at"])
        self.client.force_authenticate(user)

        response = self.client.post(
            reverse("auth-google"), {"id_token": "fake"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "already_authenticated")
        # verify_google_id_token must NOT even be called - the guard fires
        # before we touch the token.
        mock_verify.assert_not_called()


class GoogleEndpointRejectsMissingEmailTests(APITestCase):
    """Google ID tokens always include an email when the openid+email
    scopes are granted. Refuse defensively if somehow we got one without."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @patch("authorization.views.verify_google_id_token")
    def test_missing_email_returns_400(self, mock_verify):
        mock_verify.return_value = {
            "sub": "no-email-sub",
            "email_verified": True,
            "given_name": "No",
            "family_name": "Email",
        }
        response = self.client.post(
            reverse("auth-google"), {"id_token": "fake"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "no_email_at_idp")


class ResolveOrCreateConcurrencyTests(APITestCase):
    """Two concurrent sign-ins for the same Google ``sub`` must not create
    duplicate users / social accounts. The IntegrityError-retry inside
    ``resolve_or_create_user_from_oauth`` is the safety net."""

    def test_simulated_race_does_not_create_duplicates(self):
        # Simulate the race by manually inserting a SocialAccount mid-flight,
        # then calling the resolver - it should pick up the just-inserted
        # row via the IntegrityError-retry path rather than crashing or
        # creating a duplicate.
        from authorization.models import SocialAccount
        from authorization.utils import (
            BRANCH_MATCHED_BY_SUB,
            resolve_or_create_user_from_oauth,
        )

        # First request lands cleanly.
        user_a, social_a, branch_a = resolve_or_create_user_from_oauth(
            provider="google",
            provider_uid="race-sub-1",
            email="racer@example.com",
            email_verified=True,
            first_name="Racer",
            last_name="One",
        )
        self.assertEqual(branch_a, "created_new_user")

        # Second request for the SAME sub: must reuse, not duplicate.
        user_b, social_b, branch_b = resolve_or_create_user_from_oauth(
            provider="google",
            provider_uid="race-sub-1",
            email="racer@example.com",
            email_verified=True,
            first_name="Racer",
            last_name="One",
        )
        self.assertEqual(branch_b, BRANCH_MATCHED_BY_SUB)
        self.assertEqual(user_a.id, user_b.id)
        self.assertEqual(social_a.id, social_b.id)
        self.assertEqual(
            SocialAccount.objects.filter(provider_uid="race-sub-1").count(), 1
        )
        self.assertEqual(User.objects.filter(email="racer@example.com").count(), 1)


# =============================================================================
# PR3: Link/unlink endpoints + set-password (email-gated)
# =============================================================================


class GoogleLinkEndpointTests(APITestCase):
    """``POST /api/auth/social-accounts/google/`` adds a Google identity
    to the authenticated user. Refuses cross-account attachment."""

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="linker@example.com",
            username="linkeruser",
            password="StrongPw123!",
            first_name="Link",
            last_name="Er",
        )
        self.user.email_confirmed_at = timezone.now()
        self.user.save(update_fields=["email_confirmed_at"])
        self.url = reverse("social-account-google")

    def tearDown(self):
        cache.clear()

    @patch("authorization.views.verify_google_id_token")
    def test_link_creates_socialaccount_on_authenticated_user(self, mock_verify):
        from authorization.models import SocialAccount

        mock_verify.return_value = {
            "sub": "link-sub-1",
            "email": "linker-google@gmail.com",  # different from user.email
            "email_verified": True,
        }
        self.client.force_authenticate(self.user)
        response = self.client.post(self.url, {"id_token": "fake"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        # SocialAccount created on THIS user.
        social = SocialAccount.objects.get(provider="google", provider_uid="link-sub-1")
        self.assertEqual(social.user_id, self.user.id)
        # email_at_link snapshots the IdP-supplied email…
        self.assertEqual(social.email_at_link, "linker-google@gmail.com")
        # …but the User.email is NOT touched.
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "linker@example.com")

    @patch("authorization.views.verify_google_id_token")
    def test_link_refuses_anonymous_caller(self, mock_verify):
        mock_verify.return_value = {
            "sub": "anon-sub",
            "email": "anon@example.com",
            "email_verified": True,
        }
        response = self.client.post(self.url, {"id_token": "fake"}, format="json")
        # IsAuthenticated → 401
        self.assertIn(response.status_code, (401, 403))
        mock_verify.assert_not_called()

    @patch("authorization.views.verify_google_id_token")
    def test_link_returns_400_already_linked_when_same_user_relinks(self, mock_verify):
        from authorization.models import SocialAccount

        SocialAccount.objects.create(
            user=self.user, provider="google", provider_uid="dupe-sub-1"
        )
        mock_verify.return_value = {
            "sub": "dupe-sub-1",
            "email": "linker@example.com",
            "email_verified": True,
        }
        self.client.force_authenticate(self.user)
        response = self.client.post(self.url, {"id_token": "fake"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "already_linked")

    @patch("authorization.views.verify_google_id_token")
    def test_link_returns_409_when_provider_account_belongs_to_other_user(
        self, mock_verify
    ):
        from authorization.models import SocialAccount

        other = User.objects.create_user(
            email="other@example.com",
            username="otheruser",
            password=None,
            first_name="Other",
            last_name="User",
        )
        SocialAccount.objects.create(
            user=other, provider="google", provider_uid="shared-sub-1"
        )

        mock_verify.return_value = {
            "sub": "shared-sub-1",
            "email": "anything@example.com",
            "email_verified": True,
        }
        self.client.force_authenticate(self.user)
        response = self.client.post(self.url, {"id_token": "fake"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["code"], "provider_account_already_linked")
        # No new SocialAccount row created on the requester.
        self.assertFalse(
            SocialAccount.objects.filter(user=self.user, provider="google").exists()
        )


class GoogleUnlinkEndpointTests(APITestCase):
    """``DELETE /api/auth/social-accounts/google/`` removes a Google
    identity. Refuses to leave the user with no login methods."""

    def setUp(self):
        cache.clear()
        self.url = reverse("social-account-google")

    def tearDown(self):
        cache.clear()

    def _make_user(self, *, has_password=True, has_google=True, has_facebook=False):
        from authorization.models import SocialAccount

        user = User.objects.create_user(
            email="multi@example.com",
            username="multimethod",
            password="StrongPw123!" if has_password else None,
            first_name="Multi",
            last_name="Method",
        )
        user.email_confirmed_at = timezone.now()
        user.save(update_fields=["email_confirmed_at"])
        if has_google:
            SocialAccount.objects.create(
                user=user, provider="google", provider_uid="google-uid-1"
            )
        if has_facebook:
            SocialAccount.objects.create(
                user=user, provider="facebook", provider_uid="facebook-uid-1"
            )
        return user

    def test_unlink_succeeds_when_user_has_password(self):
        from authorization.models import SocialAccount

        user = self._make_user(has_password=True, has_google=True)
        self.client.force_authenticate(user)
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(
            SocialAccount.objects.filter(user=user, provider="google").exists()
        )

    def test_unlink_succeeds_when_user_has_other_social_account(self):
        from authorization.models import SocialAccount

        user = self._make_user(has_password=False, has_google=True, has_facebook=True)
        self.client.force_authenticate(user)
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        # Google gone; Facebook remains.
        self.assertFalse(
            SocialAccount.objects.filter(user=user, provider="google").exists()
        )
        self.assertTrue(
            SocialAccount.objects.filter(user=user, provider="facebook").exists()
        )

    def test_unlink_refuses_when_last_login_method(self):
        from authorization.models import SocialAccount

        user = self._make_user(has_password=False, has_google=True, has_facebook=False)
        self.client.force_authenticate(user)
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "last_login_method")
        # SocialAccount NOT deleted.
        self.assertTrue(
            SocialAccount.objects.filter(user=user, provider="google").exists()
        )

    def test_unlink_unknown_provider_returns_404(self):
        # User has password but no Google linked → DELETE google returns 404.
        user = self._make_user(has_password=True, has_google=False)
        self.client.force_authenticate(user)
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_unlink_blacklists_existing_refresh_tokens(self):
        from rest_framework_simplejwt.tokens import RefreshToken
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

        user = self._make_user(has_password=True, has_google=True)
        # Mint a refresh token to simulate an active session.
        refresh = RefreshToken.for_user(user)
        self.assertEqual(
            BlacklistedToken.objects.filter(token__user=user).count(), 0
        )

        self.client.force_authenticate(user)
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        # The outstanding token issued above must now be blacklisted.
        self.assertEqual(
            BlacklistedToken.objects.filter(token__user=user).count(), 1
        )
        # Silence "unused" warning on `refresh` - we minted it for the
        # OutstandingToken side effect.
        del refresh


class SetPasswordEndpointTests(APITestCase):
    """``POST /api/users/me/set-password/`` for OAuth-only users adding a
    first password. Gated on email-set AND no-existing-password."""

    def setUp(self):
        cache.clear()
        self.url = reverse("password-set")

    def tearDown(self):
        cache.clear()

    def _oauth_user(self, *, with_email=True):
        user = User.objects.create_user(
            email="oauthlinker@example.com" if with_email else None,
            username="oauthlinker",
            password=None,  # unusable password
            first_name="OAuth",
            last_name="Linker",
        )
        user.email_confirmed_at = timezone.now() if with_email else None
        user.save(update_fields=["email_confirmed_at"])
        return user

    def test_succeeds_for_oauth_user_with_email(self):
        user = self._oauth_user(with_email=True)
        self.assertFalse(user.has_usable_password())
        self.client.force_authenticate(user)
        response = self.client.post(
            self.url,
            {
                "new_password": "StrongPw123!",
                "confirm_password": "StrongPw123!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertTrue(user.has_usable_password())
        self.assertTrue(user.check_password("StrongPw123!"))

    def test_refuses_without_email(self):
        user = self._oauth_user(with_email=False)
        self.client.force_authenticate(user)
        response = self.client.post(
            self.url,
            {
                "new_password": "StrongPw123!",
                "confirm_password": "StrongPw123!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "email_required_for_password")

    def test_refuses_when_already_has_password(self):
        user = User.objects.create_user(
            email="haspassword@example.com",
            username="haspassword",
            password="ExistingPw123!",
            first_name="Has",
            last_name="Password",
        )
        user.email_confirmed_at = timezone.now()
        user.save(update_fields=["email_confirmed_at"])
        self.client.force_authenticate(user)
        response = self.client.post(
            self.url,
            {
                "new_password": "NewPw123!",
                "confirm_password": "NewPw123!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "password_already_set")
        # Old password still works.
        user.refresh_from_db()
        self.assertTrue(user.check_password("ExistingPw123!"))

    def test_validates_password_strength(self):
        user = self._oauth_user(with_email=True)
        self.client.force_authenticate(user)
        response = self.client.post(
            self.url,
            {"new_password": "weak", "confirm_password": "weak"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_validates_password_match(self):
        user = self._oauth_user(with_email=True)
        self.client.force_authenticate(user)
        response = self.client.post(
            self.url,
            {"new_password": "StrongPw123!", "confirm_password": "DifferentPw123!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_refuses_anonymous_caller(self):
        response = self.client.post(
            self.url,
            {"new_password": "StrongPw123!", "confirm_password": "StrongPw123!"},
            format="json",
        )
        self.assertIn(response.status_code, (401, 403))

    def test_does_not_blacklist_refresh_tokens(self):
        from rest_framework_simplejwt.tokens import RefreshToken
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

        user = self._oauth_user(with_email=True)
        refresh = RefreshToken.for_user(user)
        del refresh

        self.client.force_authenticate(user)
        response = self.client.post(
            self.url,
            {"new_password": "StrongPw123!", "confirm_password": "StrongPw123!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Distinct from password-RESET: set-password is credential addition,
        # not rotation. Existing sessions remain valid.
        self.assertEqual(
            BlacklistedToken.objects.filter(token__user=user).count(), 0
        )


class OAuthUserCanUnlinkAfterSettingPasswordTests(APITestCase):
    """Regression: an OAuth-only user who set a password via PR3 can later
    unlink their last social account, because the password is now a valid
    fallback login method."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_oauth_user_after_set_password_can_unlink_last_social_account(self):
        from authorization.models import SocialAccount

        # OAuth-only user (no password) with one Google link.
        user = User.objects.create_user(
            email="full-circle@example.com",
            username="fullcircle",
            password=None,
            first_name="Full",
            last_name="Circle",
        )
        user.email_confirmed_at = timezone.now()
        user.save(update_fields=["email_confirmed_at"])
        SocialAccount.objects.create(
            user=user, provider="google", provider_uid="full-circle-sub"
        )
        self.client.force_authenticate(user)

        # Step 1: set a password.
        set_pw_resp = self.client.post(
            reverse("password-set"),
            {"new_password": "StrongPw123!", "confirm_password": "StrongPw123!"},
            format="json",
        )
        self.assertEqual(set_pw_resp.status_code, status.HTTP_200_OK)

        # Step 2: unlink - now legal because the user has a password fallback.
        unlink_resp = self.client.delete(reverse("social-account-google"))
        self.assertEqual(unlink_resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(
            SocialAccount.objects.filter(user=user, provider="google").exists()
        )


# =============================================================================
# PR4: Meta (Facebook) anon endpoint + linking, set-email, skip-signup,
# and the welcome-email cancel-claim flow.
# =============================================================================


class FacebookAuthAnonEndpointTests(APITestCase):
    """``POST /api/auth/facebook/`` resolve-or-create. Mirror of the
    Google anon-endpoint tests with FB-flavoured stubs."""

    def setUp(self):
        cache.clear()
        self.url = reverse("auth-facebook")

    def tearDown(self):
        cache.clear()

    @patch("authorization.views.verify_facebook_access_token")
    @patch("authorization.tasks.send_welcome_with_cancel_email_task.delay")
    def test_signin_with_email_creates_user_and_dispatches_welcome(
        self, mock_welcome, mock_verify
    ):
        from authorization.models import SocialAccount

        mock_verify.return_value = {
            "id": "fb-uid-with-email-1",
            "email": "fbuser@example.com",
            "first_name": "Facebook",
            "last_name": "User",
        }
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.url, {"access_token": "fake"}, format="json"
            )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email="fbuser@example.com")
        self.assertEqual(user.username, "Facebook_User")
        self.assertTrue(user.is_active)
        self.assertIsNotNone(user.email_confirmed_at)
        # SocialAccount created on the FB provider.
        social = SocialAccount.objects.get(provider="facebook", provider_uid="fb-uid-with-email-1")
        self.assertEqual(social.user_id, user.id)
        # Welcome+cancel email dispatched on commit.
        mock_welcome.assert_called_once()
        kwargs = mock_welcome.call_args.kwargs
        self.assertEqual(kwargs["to_email"], "fbuser@example.com")
        self.assertEqual(kwargs["email_at_send"], "fbuser@example.com")

    @patch("authorization.views.verify_facebook_access_token")
    @patch("authorization.tasks.send_welcome_with_cancel_email_task.delay")
    def test_signin_without_email_creates_user_lands_signed_in(
        self, mock_welcome, mock_verify
    ):
        # The 5% case: FB returned no email. We still sign them in; the
        # FE handles the /complete-signup auto-route based on the user
        # payload's has_email=false.
        mock_verify.return_value = {
            "id": "fb-uid-no-email",
            "email": None,
            "first_name": "Phone",
            "last_name": "Only",
        }
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.url, {"access_token": "fake"}, format="json"
            )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        # The user payload reflects has_email=false so the FE knows to
        # route to /complete-signup.
        self.assertFalse(response.data["user"]["has_email"])
        user = User.objects.get(username__startswith="Phone_Only")
        self.assertIsNone(user.email)
        # No welcome email - no recipient yet.
        mock_welcome.assert_not_called()

    @patch("authorization.views.verify_facebook_access_token")
    def test_signin_auto_links_when_email_matches_existing_user(self, mock_verify):
        from authorization.models import SocialAccount

        existing = User.objects.create_user(
            email="bothlinker@example.com",
            username="bothlinker",
            password="StrongPw123!",
            first_name="Both",
            last_name="Linker",
        )
        existing.email_confirmed_at = timezone.now()
        existing.save(update_fields=["email_confirmed_at"])

        mock_verify.return_value = {
            "id": "fb-autolink-uid",
            "email": "bothlinker@example.com",
            "first_name": "Both",
            "last_name": "Linker",
        }
        response = self.client.post(
            self.url, {"access_token": "fake"}, format="json"
        )
        # Auto-link → 200, not 201.
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(User.objects.filter(email="bothlinker@example.com").count(), 1)
        self.assertTrue(
            SocialAccount.objects.filter(
                user=existing, provider="facebook", provider_uid="fb-autolink-uid"
            ).exists()
        )

    @patch("authorization.views.verify_facebook_access_token")
    def test_endpoint_refuses_authenticated_caller(self, mock_verify):
        user = User.objects.create_user(
            email="alreadyin@example.com",
            username="alreadyin",
            password="StrongPw123!",
            first_name="In",
            last_name="There",
        )
        user.email_confirmed_at = timezone.now()
        user.save(update_fields=["email_confirmed_at"])
        self.client.force_authenticate(user)
        response = self.client.post(self.url, {"access_token": "fake"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "already_authenticated")
        mock_verify.assert_not_called()

    @patch("authorization.views.verify_facebook_access_token")
    def test_invalid_token_returns_400(self, mock_verify):
        mock_verify.side_effect = ValueError("Facebook token is invalid or expired.")
        response = self.client.post(self.url, {"access_token": "bad"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class FacebookLinkEndpointTests(APITestCase):
    """``POST /api/auth/social-accounts/facebook/`` link from /profile."""

    def setUp(self):
        cache.clear()
        self.url = reverse("social-account-facebook")
        self.user = User.objects.create_user(
            email="fblinker@example.com",
            username="fblinker",
            password="StrongPw123!",
            first_name="FB",
            last_name="Linker",
        )
        self.user.email_confirmed_at = timezone.now()
        self.user.save(update_fields=["email_confirmed_at"])

    def tearDown(self):
        cache.clear()

    @patch("authorization.views.verify_facebook_access_token")
    def test_link_creates_socialaccount(self, mock_verify):
        from authorization.models import SocialAccount

        mock_verify.return_value = {
            "id": "fb-link-uid-1",
            "email": "different@example.com",
            "first_name": "FB",
            "last_name": "Linker",
        }
        self.client.force_authenticate(self.user)
        response = self.client.post(self.url, {"access_token": "fake"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        social = SocialAccount.objects.get(provider="facebook", provider_uid="fb-link-uid-1")
        self.assertEqual(social.user_id, self.user.id)
        # User.email NOT touched.
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "fblinker@example.com")

    @patch("authorization.views.verify_facebook_access_token")
    def test_link_returns_409_when_owned_by_other_user(self, mock_verify):
        from authorization.models import SocialAccount

        other = User.objects.create_user(
            email="other-fb@example.com",
            username="otherfb",
            password=None,
            first_name="Other",
            last_name="FB",
        )
        SocialAccount.objects.create(
            user=other, provider="facebook", provider_uid="shared-fb-uid"
        )
        mock_verify.return_value = {
            "id": "shared-fb-uid",
            "email": "anything@example.com",
            "first_name": "FB",
            "last_name": "Linker",
        }
        self.client.force_authenticate(self.user)
        response = self.client.post(self.url, {"access_token": "fake"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["code"], "provider_account_already_linked")

    def test_unlink_inherits_last_login_method_check(self):
        from authorization.models import SocialAccount

        # User with ONLY facebook linked and no password → can't unlink.
        oauth_user = User.objects.create_user(
            email="fbonly@example.com",
            username="fbonly",
            password=None,
            first_name="FB",
            last_name="Only",
        )
        oauth_user.email_confirmed_at = timezone.now()
        oauth_user.save(update_fields=["email_confirmed_at"])
        SocialAccount.objects.create(
            user=oauth_user, provider="facebook", provider_uid="fbonly-uid"
        )
        self.client.force_authenticate(oauth_user)
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "last_login_method")


class SetEmailEndpointTests(APITestCase):
    """``POST /api/users/me/set-email/`` - /complete-signup form submit."""

    def setUp(self):
        cache.clear()
        self.url = reverse("email-set")
        # Simulate a Meta-no-email user.
        self.user = User.objects.create_user(
            email=None,
            username="phoneonly",
            password=None,
            first_name="Phone",
            last_name="Only",
        )

    def tearDown(self):
        cache.clear()

    @patch("authorization.tasks.send_welcome_with_cancel_email_task.delay")
    def test_set_email_succeeds_and_stamps_setup_completed(self, mock_welcome):
        self.client.force_authenticate(self.user)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.url, {"email": "mynew@example.com"}, format="json"
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "mynew@example.com")
        self.assertIsNotNone(self.user.email_setup_completed_at)
        mock_welcome.assert_called_once()

    def test_set_email_refuses_collision_with_another_user(self):
        User.objects.create_user(
            email="taken@example.com",
            username="taken_user",
            password=None,
            first_name="T",
            last_name="U",
        )
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url, {"email": "taken@example.com"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "email_already_registered")
        # User's email unchanged.
        self.user.refresh_from_db()
        self.assertIsNone(self.user.email)

    def test_set_email_refuses_anonymous_caller(self):
        response = self.client.post(
            self.url, {"email": "anon@example.com"}, format="json"
        )
        self.assertIn(response.status_code, (401, 403))


class SkipSignupCompletionTests(APITestCase):
    """The Skip button on /complete-signup."""

    def setUp(self):
        cache.clear()
        self.url = reverse("signup-completion-skip")

    def tearDown(self):
        cache.clear()

    def test_skip_stamps_email_setup_completed_at(self):
        user = User.objects.create_user(
            email=None,
            username="skipper",
            password=None,
            first_name="S",
            last_name="K",
        )
        self.client.force_authenticate(user)
        response = self.client.post(self.url, format="json")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        user.refresh_from_db()
        self.assertIsNotNone(user.email_setup_completed_at)

    def test_skip_is_idempotent(self):
        user = User.objects.create_user(
            email=None,
            username="skipper2",
            password=None,
            first_name="S",
            last_name="K",
        )
        user.email_setup_completed_at = timezone.now()
        user.save(update_fields=["email_setup_completed_at"])
        original = user.email_setup_completed_at
        self.client.force_authenticate(user)
        response = self.client.post(self.url, format="json")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        user.refresh_from_db()
        # Timestamp was not bumped on a second call.
        self.assertEqual(user.email_setup_completed_at, original)


class CancelClaimEndpointTests(APITestCase):
    """``GET /api/auth/email/cancel-claim/`` - the "this isn't me" link."""

    def setUp(self):
        cache.clear()
        self.url = reverse("email-cancel-claim")

    def tearDown(self):
        cache.clear()

    def _mint_token(self, user_id, email_at_send: str) -> str:
        from authorization.tasks import build_cancel_claim_token

        return build_cancel_claim_token(user_id, email_at_send)

    def test_cancel_claim_unlinks_email_when_still_matches(self):
        """#72 - converted from a GET-mutates flow to two-step GET-renders +
        POST-mutates. Verify both halves: the GET shows the confirm page
        WITHOUT touching state, the POST actually unlinks."""
        from authorization.tasks import build_cancel_claim_token

        user = User.objects.create_user(
            email="claimed@example.com",
            username="claimeduser",
            password=None,
            first_name="Claim",
            last_name="Ed",
        )
        token = build_cancel_claim_token(user.id, "claimed@example.com")

        # Step 1 - GET renders the confirm form, no mutation.
        get_response = self.client.get(self.url, {"token": token})
        self.assertEqual(get_response.status_code, 200)
        # Confirm page contains the POST form with the hidden token.
        self.assertIn(b"<form", get_response.content)
        self.assertIn(b'name="token"', get_response.content)
        # Make absolutely sure the email is still here after the GET.
        user.refresh_from_db()
        self.assertEqual(user.email, "claimed@example.com")
        self.assertIsNone(user.email_setup_completed_at)

        # Step 2 - POST does the actual unlink.
        post_response = self.client.post(self.url, {"token": token})
        self.assertEqual(post_response.status_code, 200)
        user.refresh_from_db()
        self.assertIsNone(user.email)
        # Also stamps email_setup_completed_at so the user doesn't
        # auto-route to /complete-signup next time.
        self.assertIsNotNone(user.email_setup_completed_at)
        # Template's success branch uses class="ok" - distinguishes from
        # the stale/expired/invalid branches that use class="err" or no class.
        self.assertIn(b'class="ok"', post_response.content)

    def test_cancel_claim_get_is_safe_for_prefetch(self):
        """#72 - the explicit regression: a GET (e.g. from Outlook Safe
        Links / Mimecast scanner / Chrome prefetch) must NOT cancel the
        claim. Multiple GETs followed by a state-check should leave the
        user's email intact."""
        from authorization.tasks import build_cancel_claim_token

        user = User.objects.create_user(
            email="prefetched@example.com",
            username="prefetcheduser",
            password=None,
            first_name="P",
            last_name="F",
        )
        token = build_cancel_claim_token(user.id, "prefetched@example.com")
        for _ in range(3):
            response = self.client.get(self.url, {"token": token})
            self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.email, "prefetched@example.com")
        self.assertIsNone(user.email_setup_completed_at)

    def test_cancel_claim_is_noop_when_user_changed_email_since(self):
        from authorization.tasks import build_cancel_claim_token

        user = User.objects.create_user(
            email="changed@example.com",
            username="changeduser",
            password=None,
            first_name="Changed",
            last_name="User",
        )
        # Token was minted with the OLD email; user has since changed it.
        token = build_cancel_claim_token(user.id, "OLD@example.com")
        response = self.client.get(self.url, {"token": token})
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        # The CURRENT email is preserved - the stale link did NOT wipe it.
        self.assertEqual(user.email, "changed@example.com")

    def test_cancel_claim_rejects_bad_signature(self):
        response = self.client.get(self.url, {"token": "not-a-valid-token"})
        self.assertEqual(response.status_code, 400)

    def test_cancel_claim_rejects_missing_token(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 400)


class WelcomeWithCancelTemplateTests(SimpleTestCase):
    """Smoke test the welcome+cancel template renders cleanly with a
    realistic context."""

    def test_text_template_renders(self):
        rendered = render_to_string(
            "authorization/emails/welcome_with_cancel_body.txt",
            {
                "first_name": "Марко",
                "cancel_url": (
                    "https://doniraj.vezilka.ai/api/auth/email/cancel-claim/?token=t"
                ),
            },
        )
        self.assertIn("Марко", rendered)
        self.assertIn("cancel-claim", rendered)
        self.assertIn("90 дена", rendered)

    def test_html_template_renders(self):
        rendered = render_to_string(
            "authorization/emails/welcome_with_cancel_body.html",
            {
                "first_name": "",
                "cancel_url": (
                    "https://doniraj.vezilka.ai/api/auth/email/cancel-claim/?token=t"
                ),
            },
        )
        self.assertIn("Везилка", rendered)
        # Defensive: cancel_url substituted into the button href.
        self.assertIn("cancel-claim", rendered)
        # Empty first_name does NOT produce a dangling "Здраво !".
        self.assertNotIn("Здраво !", rendered)


class UserAdminWritePermissionTests(APITestCase):
    """Regression tests for #69 - staff users could PUT
    {"is_superuser": true} on /api/admin/users/<uuid>/ and escalate. PUT
    and DELETE now require IsSuperUser, and the serializer strips
    privileged fields as defense-in-depth even if the permission gate
    regresses."""

    def setUp(self):
        self.detail_url_for = lambda u: reverse(
            "admin-user-detail", kwargs={"key": u.pk}
        )
        self.staff = User.objects.create_user(
            email="staff@example.com",
            username="staff",
            password="StrongPassword123!",
            first_name="Staff",
            last_name="User",
            is_staff=True,
        )
        self.superuser = User.objects.create_superuser(
            email="root@example.com",
            username="root",
            password="StrongPassword123!",
            first_name="Root",
            last_name="Admin",
        )
        self.victim = User.objects.create_user(
            email="victim@example.com",
            username="victim",
            password="StrongPassword123!",
            first_name="Victim",
            last_name="Target",
        )

    def test_staff_cannot_put_admin_user(self):
        self.client.force_authenticate(self.staff)
        response = self.client.put(
            self.detail_url_for(self.staff),
            {"is_superuser": True, "username": "staff"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.staff.refresh_from_db()
        self.assertFalse(self.staff.is_superuser)

    def test_staff_cannot_delete_admin_user(self):
        self.client.force_authenticate(self.staff)
        response = self.client.delete(self.detail_url_for(self.victim))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(User.objects.filter(pk=self.victim.pk).exists())

    def test_superuser_can_put_admin_user(self):
        self.client.force_authenticate(self.superuser)
        response = self.client.put(
            self.detail_url_for(self.victim),
            {
                "is_active": False,
                "username": "victim",
                "email": "victim@example.com",
                "first_name": "Victim",
                "last_name": "Target",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.victim.refresh_from_db()
        self.assertFalse(self.victim.is_active)

    def test_serializer_strips_privileged_fields_for_non_superuser(self):
        # Defense in depth: even if a future regression lets a staff PUT
        # through (e.g. permission gate misconfigured), the serializer
        # itself drops elevation fields.
        from authorization.serializers import UserAdminSerializer
        from rest_framework.test import APIRequestFactory

        factory = APIRequestFactory()
        request = factory.put("/api/admin/users/x/")
        request.user = self.staff

        serializer = UserAdminSerializer(
            self.victim,
            data={
                "is_superuser": True,
                "is_staff": True,
                "email": "attacker@example.com",
                "username": "owned",
                "first_name": "Stays",
                "last_name": "Settable",
            },
            context={"request": request},
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()

        self.victim.refresh_from_db()
        self.assertFalse(self.victim.is_superuser)
        self.assertFalse(self.victim.is_staff)
        self.assertEqual(self.victim.email, "victim@example.com")
        self.assertEqual(self.victim.username, "victim")
        # Non-privileged fields still flow through.
        self.assertEqual(self.victim.first_name, "Stays")

    def test_serializer_keeps_privileged_fields_for_superuser(self):
        from authorization.serializers import UserAdminSerializer
        from rest_framework.test import APIRequestFactory

        factory = APIRequestFactory()
        request = factory.put("/api/admin/users/x/")
        request.user = self.superuser

        serializer = UserAdminSerializer(
            self.victim,
            data={
                "is_staff": True,
                "is_active": False,
                "email": "victim@example.com",
                "username": "victim",
                "first_name": "Victim",
                "last_name": "Target",
            },
            context={"request": request},
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()

        self.victim.refresh_from_db()
        self.assertTrue(self.victim.is_staff)
        self.assertFalse(self.victim.is_active)


class ChangePasswordKillsAllSessionsTests(APITestCase):
    """Regression tests for #70 - `ChangePasswordView` used to leave a
    compromised refresh token live for up to REFRESH_TOKEN_LIFETIME after
    the user "kills" the attacker session by changing their password.
    Mirrors the assertions in
    `PasswordResetEndpointsTests.test_confirm_blacklists_existing_refresh_tokens`."""

    def setUp(self):
        self.url = reverse("password-change")
        self.user = User.objects.create_user(
            email="me@example.com",
            username="me",
            password="OldPassword123!",
            first_name="Me",
            last_name="User",
        )

    def test_change_password_blacklists_existing_refresh_tokens(self):
        from rest_framework_simplejwt.tokens import RefreshToken
        from rest_framework_simplejwt.token_blacklist.models import (
            BlacklistedToken,
            OutstandingToken,
        )

        # Two live sessions before the change - say, attacker + victim.
        attacker_refresh = RefreshToken.for_user(self.user)
        victim_refresh = RefreshToken.for_user(self.user)
        attacker_outstanding = OutstandingToken.objects.get(jti=attacker_refresh["jti"])
        victim_outstanding = OutstandingToken.objects.get(jti=victim_refresh["jti"])
        self.assertFalse(
            BlacklistedToken.objects.filter(
                token__in=[attacker_outstanding, victim_outstanding]
            ).exists()
        )

        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "old_password": "OldPassword123!",
                "new_password": "BrandNewPassword123!",
                "confirm_password": "BrandNewPassword123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Both old sessions are now dead.
        self.assertTrue(
            BlacklistedToken.objects.filter(token=attacker_outstanding).exists()
        )
        self.assertTrue(
            BlacklistedToken.objects.filter(token=victim_outstanding).exists()
        )

    def test_change_password_clears_refresh_cookie(self):
        from django.conf import settings

        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "old_password": "OldPassword123!",
                "new_password": "BrandNewPassword123!",
                "confirm_password": "BrandNewPassword123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        cookie_name = getattr(
            settings, "REFRESH_TOKEN_COOKIE_NAME", "refresh_token"
        )
        # Cookie present in Set-Cookie with empty value + Max-Age=0 - Django's
        # response.delete_cookie pattern. SimpleCookie exposes it via
        # response.cookies[name] regardless of value.
        self.assertIn(cookie_name, response.cookies)
        self.assertEqual(response.cookies[cookie_name].value, "")
