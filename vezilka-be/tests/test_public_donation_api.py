"""Public donation API — AI crawlers + browser extension.

Covers the three identity modes (crawler API key / signed-in user / anonymous),
dedup, the Macedonian language gate (monkeypatched — the real py3langid model is
not needed in tests), points + daily cap, batch, read-back scoping, media bytes,
and throttling. Runs against a throwaway MEDIA_ROOT.
"""

import io
import shutil
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from donations.models import PublicApiKey, PublicDonation

User = get_user_model()

TEXT_URL = "/api/public/v1/donations/text/"
IMAGE_URL = "/api/public/v1/donations/image/"
DETAIL_URL = "/api/public/v1/donations/{}/"
_MEDIA_TMP = tempfile.mkdtemp(prefix="vezilka-pubdon-test-")

MK = (True, "mk", 0.99)
NOT_MK = (False, "en", 0.99)


def _mk_patch(result):
    # views_public imports is_macedonian at module load, so patch it there.
    return patch("donations.views_public.is_macedonian", return_value=result)


def _png_upload(name="x.png", size=(30, 20)):
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


@override_settings(
    MEDIA_ROOT=_MEDIA_TMP,
    PUBLIC_DONATION_ALLOW_ANONYMOUS=True,
    PUBLIC_DONATION_KEY_THROTTLE_RATE="1000/minute",
    PUBLIC_DONATION_USER_THROTTLE_RATE="1000/minute",
    PUBLIC_DONATION_ANON_THROTTLE_RATE="1000/minute",
    PUBLIC_DONATION_MIN_TEXT_CHARS=5,
    PUBLIC_DONATION_MIN_LANG_CONFIDENCE=0.5,
    PUBLIC_DONATION_POINTS_PER_ITEM=10,
    PUBLIC_DONATION_DAILY_POINT_CAP=25,
)
class PublicDonationApiTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(_MEDIA_TMP, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        cache.clear()  # reset throttle counters between tests
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="pd@example.com",
            password="x",
            username="pd_user",
            first_name="Pub",
            last_name="Don",
        )
        self.key_row, self.raw_key = PublicApiKey.issue(label="test crawler")

    def _post_text(self, text="Здраво свету, ова е тест реченица", url="https://mk.example/a", **extra):
        return self.client.post(
            TEXT_URL, {"source_url": url, "text": text}, format="json", **extra
        )

    # --- auth modes ---------------------------------------------------------
    def test_crawler_key_accepted_but_earns_no_points(self):
        with _mk_patch(MK):
            r = self._post_text(HTTP_X_DONATION_API_KEY=self.raw_key)
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertEqual(body["accepted"], 1)
        res = body["results"][0]
        self.assertEqual(res["status"], "accepted")
        self.assertEqual(res["awardedPoints"], 0)
        d = PublicDonation.objects.get(id=res["id"])
        self.assertEqual(d.requester_label, "test crawler")
        self.assertEqual(d.api_key_id, self.key_row.id)
        self.assertIsNone(d.owner_id)
        self.assertEqual(d.detected_language, "mk")

    def test_signed_in_user_earns_points(self):
        self.client.force_authenticate(self.user)
        with _mk_patch(MK):
            r = self._post_text()
        res = r.json()["results"][0]
        self.assertEqual(res["status"], "accepted")
        self.assertEqual(res["awardedPoints"], 10)
        self.user.refresh_from_db()
        self.assertEqual(self.user.public_donation_points, 10)
        self.assertEqual(self.user.total_points, 10)
        self.assertEqual(self.user.leaderboard_points, 10.0)

    def test_anonymous_accepted_no_points_but_ip_hashed(self):
        with _mk_patch(MK):
            r = self._post_text(url="https://mk.example/anon")
        res = r.json()["results"][0]
        self.assertEqual(res["status"], "accepted")
        self.assertEqual(res["awardedPoints"], 0)
        d = PublicDonation.objects.get(id=res["id"])
        self.assertIsNone(d.owner_id)
        self.assertEqual(d.requester_label, "")
        self.assertTrue(d.owner_ip_hash)  # anon gets an IP hash (GDPR-safe)

    def test_invalid_api_key_rejected(self):
        r = self._post_text(HTTP_X_DONATION_API_KEY="not-a-real-key")
        # 401 (not 403): the view keeps JWTAuthentication enabled for the Bearer
        # mode, so DRF answers "no/invalid credentials" with 401 + WWW-Authenticate.
        self.assertEqual(r.status_code, 401)

    def test_revoked_api_key_rejected(self):
        self.key_row.is_active = False
        self.key_row.save(update_fields=["is_active"])
        r = self._post_text(HTTP_X_DONATION_API_KEY=self.raw_key)
        # 401 (not 403): the view keeps JWTAuthentication enabled for the Bearer
        # mode, so DRF answers "no/invalid credentials" with 401 + WWW-Authenticate.
        self.assertEqual(r.status_code, 401)

    def test_anonymous_blocked_when_disabled(self):
        with override_settings(PUBLIC_DONATION_ALLOW_ANONYMOUS=False):
            r = self._post_text()
        # 401 (not 403): the view keeps JWTAuthentication enabled for the Bearer
        # mode, so DRF answers "no/invalid credentials" with 401 + WWW-Authenticate.
        self.assertEqual(r.status_code, 401)

    # --- dedup + language gate ---------------------------------------------
    def test_duplicate_text_deduped_no_double_points(self):
        self.client.force_authenticate(self.user)
        with _mk_patch(MK):
            self._post_text(text="Уникатен текст за тест еден два три")
            r2 = self._post_text(text="Уникатен текст за тест еден два три")
        body = r2.json()
        self.assertEqual(body["duplicates"], 1)
        self.assertTrue(body["results"][0]["deduped"])
        self.assertEqual(PublicDonation.objects.filter(content_type="text").count(), 1)
        self.user.refresh_from_db()
        self.assertEqual(self.user.public_donation_points, 10)  # not doubled

    def test_non_macedonian_rejected_and_not_persisted(self):
        with _mk_patch(NOT_MK):
            r = self._post_text(text="This is an english sentence, not Macedonian.")
        res = r.json()["results"][0]
        self.assertEqual(res["status"], "rejected")
        self.assertEqual(res["rejectionReason"], "not_macedonian")
        self.assertIsNone(res["id"])
        self.assertEqual(PublicDonation.objects.count(), 0)

    def test_missing_source_url_rejected(self):
        with _mk_patch(MK):
            r = self.client.post(
                TEXT_URL, {"text": "Некој текст без извор тука"}, format="json"
            )
        self.assertEqual(r.json()["results"][0]["rejectionReason"], "missing_source_url")

    def test_short_text_rejected(self):
        with _mk_patch(MK):
            r = self._post_text(text="кус")
        self.assertEqual(r.json()["results"][0]["rejectionReason"], "text_too_short")

    # --- batch --------------------------------------------------------------
    def test_batch_submission(self):
        payload = {
            "items": [
                {"source_url": "https://mk.example/1", "text": "Прв текст за серија тест"},
                {"source_url": "https://mk.example/2", "text": "Втор текст за серија тест"},
            ]
        }
        with _mk_patch(MK):
            r = self.client.post(
                TEXT_URL, payload, format="json", HTTP_X_DONATION_API_KEY=self.raw_key
            )
        body = r.json()
        self.assertEqual(body["total"], 2)
        self.assertEqual(body["accepted"], 2)
        self.assertEqual(PublicDonation.objects.count(), 2)

    # --- points daily cap ---------------------------------------------------
    def test_daily_point_cap(self):
        self.client.force_authenticate(self.user)
        with _mk_patch(MK):
            for i in range(3):  # 10 + 10 + (capped 5) = 25
                self._post_text(
                    text=f"Текст број {i} за лимит на поени тест",
                    url=f"https://mk.example/cap{i}",
                )
        self.user.refresh_from_db()
        self.assertEqual(self.user.public_donation_points, 25)

    # --- read-back scoping --------------------------------------------------
    def test_read_back_owner_scoped(self):
        self.client.force_authenticate(self.user)
        with _mk_patch(MK):
            did = self._post_text(text="Текст за читање назад тест сега").json()[
                "results"
            ][0]["id"]
        self.assertEqual(self.client.get(DETAIL_URL.format(did)).status_code, 200)

        other = User.objects.create_user(
            email="other@example.com",
            password="x",
            username="other_user",
            first_name="O",
            last_name="O",
        )
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(DETAIL_URL.format(did)).status_code, 404)

    # --- media --------------------------------------------------------------
    def test_image_bytes_stored_and_probed(self):
        # Media is key-only (allow_user_bearer=False), so this uses the agent key
        # rather than a signed-in user - see PublicDonationAuthModelTests.
        r = self.client.post(
            IMAGE_URL,
            {"source_url": "https://mk.example/img", "file": _png_upload(size=(30, 20))},
            format="multipart",
            HTTP_X_DONATION_API_KEY=self.raw_key,
        )
        res = r.json()["results"][0]
        self.assertEqual(res["status"], "accepted")
        d = PublicDonation.objects.get(id=res["id"])
        self.assertEqual(d.content_type, "image")
        self.assertTrue(d.file)
        self.assertEqual((d.width, d.height), (30, 20))
        self.assertTrue(d.size_bytes and d.size_bytes > 0)

    def test_image_url_only_no_bytes(self):
        r = self.client.post(
            IMAGE_URL,
            {"source_url": "https://mk.example/page", "media_url": "https://mk.example/pic.jpg"},
            format="json",
            HTTP_X_DONATION_API_KEY=self.raw_key,
        )
        res = r.json()["results"][0]
        self.assertEqual(res["status"], "accepted")
        d = PublicDonation.objects.get(id=res["id"])
        self.assertFalse(bool(d.file))
        self.assertEqual(d.media_url, "https://mk.example/pic.jpg")

    # --- throttling ---------------------------------------------------------
    def test_key_throttle_returns_429(self):
        with override_settings(PUBLIC_DONATION_KEY_THROTTLE_RATE="1/minute"), _mk_patch(MK):
            r1 = self._post_text(url="https://mk.example/t1", text="Прва порака за тротл",
                                 HTTP_X_DONATION_API_KEY=self.raw_key)
            r2 = self._post_text(url="https://mk.example/t2", text="Втора порака за тротл",
                                 HTTP_X_DONATION_API_KEY=self.raw_key)
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 429)


VIDEO_URL = "/api/public/v1/donations/video/"
AUDIO_URL = "/api/public/v1/donations/audio/"


@override_settings(
    MEDIA_ROOT=_MEDIA_TMP,
    # Production shape: anonymous off, so every donation is attributable to an
    # agent key or an account.
    PUBLIC_DONATION_ALLOW_ANONYMOUS=False,
    PUBLIC_DONATION_KEY_THROTTLE_RATE="1000/minute",
    PUBLIC_DONATION_USER_THROTTLE_RATE="1000/minute",
    PUBLIC_DONATION_ANON_THROTTLE_RATE="1000/minute",
    PUBLIC_DONATION_MIN_TEXT_CHARS=5,
    PUBLIC_DONATION_MIN_LANG_CONFIDENCE=0.5,
    PUBLIC_DONATION_POINTS_PER_ITEM=20,
    PUBLIC_DONATION_DAILY_POINT_CAP=400,
)
class PublicDonationAuthModelTests(TestCase):
    """Who may reach which endpoint.

    Students' AI agents hold an API key and may donate all four content types.
    The browser extension donates as a signed-in user, TEXT only, and earns
    points. Nobody donates anonymously. Media stays key-only because it
    auto-accepts on URL dedup alone - a points-earning Bearer path there would
    pay out for a pasted URL.
    """

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(_MEDIA_TMP, ignore_errors=True)
        super().tearDownClass()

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
        self.key_row, self.raw_key = PublicApiKey.issue(label="lab agents")

    def _text(self, **extra):
        return self.client.post(
            TEXT_URL,
            {"source_url": "https://mk.example/a", "text": "Здраво свету, ова е тест реченица"},
            format="json",
            **extra,
        )

    def _media(self, url, **extra):
        # A distinct asset per endpoint: `content_hash` for media is taken from the
        # asset URL alone and the dedup index is global across content types, so
        # reusing one URL would make the second and third calls duplicates.
        asset = url.rstrip("/").rsplit("/", 1)[-1]
        return self.client.post(
            url,
            {
                "source_url": "https://mk.example/p",
                "media_url": f"https://mk.example/a-{asset}.bin",
            },
            format="json",
            **extra,
        )

    # --- anonymous is closed everywhere -------------------------------------
    def test_anonymous_rejected_on_every_endpoint(self):
        with _mk_patch(MK):
            self.assertEqual(self._text().status_code, 401)
        for url in (IMAGE_URL, VIDEO_URL, AUDIO_URL):
            self.assertEqual(self._media(url).status_code, 401, msg=url)
        self.assertEqual(PublicDonation.objects.count(), 0)

    # --- the agent key reaches all four -------------------------------------
    def test_agent_key_accepted_on_every_endpoint(self):
        with _mk_patch(MK):
            self.assertEqual(self._text(HTTP_X_DONATION_API_KEY=self.raw_key).status_code, 201)
        for url in (IMAGE_URL, VIDEO_URL, AUDIO_URL):
            r = self._media(url, HTTP_X_DONATION_API_KEY=self.raw_key)
            self.assertEqual(r.status_code, 201, msg=url)
            # A keyed donation never earns points, whatever the per-item rate is.
            self.assertEqual(r.json()["results"][0]["awardedPoints"], 0, msg=url)

    # --- a signed-in user reaches text only ---------------------------------
    def test_signed_in_user_may_donate_text_and_earns_points(self):
        self.client.force_authenticate(self.user)
        with _mk_patch(MK):
            r = self._text()
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["results"][0]["awardedPoints"], 20)
        self.user.refresh_from_db()
        self.assertEqual(self.user.public_donation_points, 20)

    def test_signed_in_user_refused_on_media(self):
        self.client.force_authenticate(self.user)
        for url in (IMAGE_URL, VIDEO_URL, AUDIO_URL):
            # 403, not 401: the caller *is* authenticated, they are simply not
            # permitted here, so DRF does not ask them to authenticate again.
            self.assertEqual(self._media(url).status_code, 403, msg=url)
        self.assertEqual(PublicDonation.objects.count(), 0)

    def test_signed_in_user_keeps_read_back(self):
        self.client.force_authenticate(self.user)
        with _mk_patch(MK):
            donation_id = self._text().json()["results"][0]["id"]
        self.assertEqual(self.client.get(DETAIL_URL.format(donation_id)).status_code, 200)

    # --- points cap at the new rate -----------------------------------------
    def test_daily_cap_stops_earning_but_still_accepts(self):
        self.client.force_authenticate(self.user)
        with override_settings(PUBLIC_DONATION_DAILY_POINT_CAP=40), _mk_patch(MK):
            for index in range(3):  # 20 + 20 + (capped 0)
                self.client.post(
                    TEXT_URL,
                    {
                        "source_url": f"https://mk.example/cap{index}",
                        "text": f"Текст број {index} за лимит на поени тест",
                    },
                    format="json",
                )
        self.user.refresh_from_db()
        self.assertEqual(self.user.public_donation_points, 40)
        # The third page was still stored - the cap withholds points, not content.
        self.assertEqual(PublicDonation.objects.filter(content_type="text").count(), 3)


@override_settings(
    PUBLIC_DONATION_ALLOW_ANONYMOUS=False,
    PUBLIC_DONATION_KEY_THROTTLE_RATE="1000/minute",
    PUBLIC_DONATION_USER_THROTTLE_RATE="1000/minute",
    PUBLIC_DONATION_ANON_THROTTLE_RATE="1000/minute",
    PUBLIC_DONATION_MIN_TEXT_CHARS=5,
    PUBLIC_DONATION_MIN_LANG_CONFIDENCE=0.5,
)
class PublicDonationStructuredPayloadTests(TestCase):
    """`schema_version: 2` sends the page as identified prose blocks in `texts`
    and omits the whole-page `text`, which was a verbatim join of the same
    blocks. The server derives the page string from `texts`."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.key_row, self.raw_key = PublicApiKey.issue(label="structured agent")

    def _post(self, item):
        return self.client.post(
            TEXT_URL, {"items": [item]}, format="json",
            HTTP_X_DONATION_API_KEY=self.raw_key,
        )

    def test_texts_without_text_is_accepted(self):
        with _mk_patch(MK):
            r = self._post({
                "source_url": "https://mk.example/vest",
                "schema_version": 2,
                "texts": {"t1": "Владата ја усвои", "t2": "новата стратегија за дигитализација"},
            })
        self.assertEqual(r.status_code, 201)
        donation = PublicDonation.objects.get()
        self.assertEqual(
            donation.text_content,
            "Владата ја усвои новата стратегија за дигитализација",
        )

    def test_texts_hash_matches_the_same_page_sent_as_text(self):
        """Dedup parity: the derivation must reproduce what `text` used to carry,
        or every page donated before the change would re-enter the corpus."""
        joined = "Владата ја усвои новата стратегија за дигитализација"
        with _mk_patch(MK):
            first = self._post({"source_url": "https://mk.example/one", "text": joined})
            second = self._post({
                "source_url": "https://mk.example/two",  # different URL, same content
                "schema_version": 2,
                "texts": {"t1": "Владата ја усвои", "t2": "новата стратегија за дигитализација"},
            })
        self.assertEqual(first.json()["results"][0]["deduped"], False)
        self.assertEqual(second.json()["results"][0]["deduped"], True)
        self.assertEqual(PublicDonation.objects.count(), 1)

    def test_neither_field_still_rejects_as_too_short(self):
        with _mk_patch(MK):
            r = self._post({"source_url": "https://mk.example/empty", "page_title": "Празна"})
        self.assertEqual(r.json()["results"][0]["rejectionReason"], "text_too_short")
        self.assertEqual(PublicDonation.objects.count(), 0)
