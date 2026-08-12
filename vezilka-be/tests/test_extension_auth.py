"""Browser-extension sign-in: mint a dedicated token, use it as Bearer on the
public donation API, refresh it (body-based), and revoke it."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from donations.models import PublicDonation

User = get_user_model()

MINT_URL = "/api/extension/token/"
REFRESH_URL = "/api/extension/token/refresh/"
REVOKE_URL = "/api/extension/token/revoke/"
TEXT_URL = "/api/public/v1/donations/text/"
ALLOWED_REDIRECT = "https://abcdefghijklmnop.chromiumapp.org/"

MK = (True, "mk", 0.99)


@override_settings(
    EXTENSION_REDIRECT_URI_ALLOWLIST=[ALLOWED_REDIRECT],
    EXTENSION_TOKEN_LIFETIME_DAYS=90,
    PUBLIC_DONATION_ALLOW_ANONYMOUS=True,
    PUBLIC_DONATION_KEY_THROTTLE_RATE="1000/minute",
    PUBLIC_DONATION_USER_THROTTLE_RATE="1000/minute",
    PUBLIC_DONATION_ANON_THROTTLE_RATE="1000/minute",
    PUBLIC_DONATION_MIN_TEXT_CHARS=5,
    PUBLIC_DONATION_POINTS_PER_ITEM=10,
    PUBLIC_DONATION_DAILY_POINT_CAP=200,
)
class ExtensionAuthTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="ext@example.com",
            password="x",
            username="ext_user",
            first_name="Ext",
            last_name="User",
        )

    def _mint(self, redirect_uri=ALLOWED_REDIRECT):
        return self.client.post(MINT_URL, {"redirect_uri": redirect_uri}, format="json")

    def test_mint_requires_authentication(self):
        self.assertEqual(self._mint().status_code, 401)

    def test_mint_rejects_disallowed_redirect_uri(self):
        self.client.force_authenticate(self.user)
        r = self._mint(redirect_uri="https://evil.example.com/")
        self.assertEqual(r.status_code, 400)

    def test_mint_returns_working_bearer_token(self):
        self.client.force_authenticate(self.user)
        r = self._mint()
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("refresh", body)
        self.assertIn("access", body)

        # The minted access token authenticates on the public donation API and
        # the donation is attributed to the user + earns points.
        fresh = APIClient()
        fresh.credentials(HTTP_AUTHORIZATION=f"Bearer {body['access']}")
        with patch("donations.views_public.is_macedonian", return_value=MK):
            dr = fresh.post(
                TEXT_URL,
                {"source_url": "https://mk.example/ext", "text": "Донирано преку екстензија тест"},
                format="json",
            )
        self.assertEqual(dr.status_code, 201)
        res = dr.json()["results"][0]
        self.assertEqual(res["awardedPoints"], 10)
        d = PublicDonation.objects.get(id=res["id"])
        self.assertEqual(d.owner_id, self.user.id)

    def test_body_based_refresh(self):
        self.client.force_authenticate(self.user)
        refresh = self._mint().json()["refresh"]
        r = self.client.post(REFRESH_URL, {"refresh": refresh}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.json())

    def test_refresh_does_not_rotate_the_extension_token(self):
        """The extension stores its refresh token once and re-presents it. Under
        the global ROTATE_REFRESH_TOKENS + BLACKLIST_AFTER_ROTATION the first
        refresh would blacklist it and the second would 401 - signing the user
        out roughly an hour in, which with anonymous donation off means the
        extension stops working entirely."""
        self.client.force_authenticate(self.user)
        refresh = self._mint().json()["refresh"]

        first = self.client.post(REFRESH_URL, {"refresh": refresh}, format="json")
        self.assertEqual(first.status_code, 200)
        # No replacement is issued: the client keeps the token it already has.
        self.assertNotIn("refresh", first.json())

        # The same token still works. This is the regression that matters.
        second = self.client.post(REFRESH_URL, {"refresh": refresh}, format="json")
        self.assertEqual(second.status_code, 200)
        self.assertIn("access", second.json())

    def test_refresh_keeps_the_long_extension_lifetime(self):
        """Rotation re-stamps expiry from the 7-day website REFRESH_TOKEN_LIFETIME,
        silently discarding the ~90-day lifetime the mint view set. Not rotating
        means the token the extension holds keeps its original expiry."""
        from rest_framework_simplejwt.tokens import RefreshToken

        self.client.force_authenticate(self.user)
        refresh = self._mint().json()["refresh"]
        before = RefreshToken(refresh)["exp"]

        self.client.post(REFRESH_URL, {"refresh": refresh}, format="json")
        self.assertEqual(RefreshToken(refresh)["exp"], before)

    def test_refresh_rejected_for_a_deactivated_user(self):
        """The stock user-active check must survive the non-rotating override."""
        self.client.force_authenticate(self.user)
        refresh = self._mint().json()["refresh"]
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        r = self.client.post(REFRESH_URL, {"refresh": refresh}, format="json")
        self.assertEqual(r.status_code, 401)

    def test_revoke_blacklists_refresh(self):
        self.client.force_authenticate(self.user)
        refresh = self._mint().json()["refresh"]
        self.assertEqual(
            self.client.post(REVOKE_URL, {"refresh": refresh}, format="json").status_code,
            204,
        )
        # After revoke the refresh no longer yields access tokens.
        anon = APIClient()
        r = anon.post(REFRESH_URL, {"refresh": refresh}, format="json")
        self.assertEqual(r.status_code, 401)
