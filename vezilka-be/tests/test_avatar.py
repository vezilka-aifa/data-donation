"""End-to-end coverage for the profile-avatar feature: upload validation,
server-side normalization, public URL exposure on /me + leaderboard, and
removal. Runs against the real Django/DRF stack with a throwaway MEDIA_ROOT
so the test never writes into the deploy media tree.
"""

import io
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

User = get_user_model()

_MEDIA_TMP = tempfile.mkdtemp(prefix="vezilka-avatar-test-")

AVATAR_URL = "/api/users/me/avatar/"
ME_URL = "/api/users/me/"
LEADERBOARD_URL = "/api/leaderboard/"


def image_upload(name="a.png", fmt="PNG", size=(400, 300), content_type="image/png"):
    buf = io.BytesIO()
    Image.new("RGB", size, (120, 30, 30)).save(buf, format=fmt)
    return SimpleUploadedFile(name, buf.getvalue(), content_type=content_type)


@override_settings(MEDIA_ROOT=_MEDIA_TMP)
class AvatarUploadTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(_MEDIA_TMP, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.user = User.objects.create_user(
            email="avatar@example.com",
            password="x",
            username="avatar_user",
            first_name="Av",
            last_name="Atar",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_upload_png_normalizes_to_square_jpeg(self):
        res = self.client.post(
            AVATAR_URL, {"avatar": image_upload(fmt="PNG")}, format="multipart"
        )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertIn("avatar_url", res.json())
        self.assertTrue(res.json()["avatar_url"])

        self.user.refresh_from_db()
        self.assertTrue(self.user.avatar)
        with Image.open(self.user.avatar.path) as stored:
            self.assertEqual(stored.format, "JPEG")
            self.assertEqual(stored.size, (256, 256))

    def test_upload_jpeg_ok(self):
        res = self.client.post(
            AVATAR_URL,
            {"avatar": image_upload(name="a.jpg", fmt="JPEG", content_type="image/jpeg")},
            format="multipart",
        )
        self.assertEqual(res.status_code, 200, res.content)

    def test_reject_gif(self):
        res = self.client.post(
            AVATAR_URL,
            {"avatar": image_upload(name="a.gif", fmt="GIF", content_type="image/gif")},
            format="multipart",
        )
        self.assertEqual(res.status_code, 400)
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)

    def test_reject_corrupt_image(self):
        bad = SimpleUploadedFile("a.png", b"definitely not an image", content_type="image/png")
        res = self.client.post(AVATAR_URL, {"avatar": bad}, format="multipart")
        self.assertEqual(res.status_code, 400)

    @override_settings(AVATAR_MAX_UPLOAD_SIZE_BYTES=512)
    def test_reject_oversize(self):
        res = self.client.post(
            AVATAR_URL, {"avatar": image_upload(size=(400, 300))}, format="multipart"
        )
        self.assertEqual(res.status_code, 400)

    @override_settings(AVATAR_MAX_INPUT_DIM=100)
    def test_reject_oversized_dimensions(self):
        res = self.client.post(
            AVATAR_URL, {"avatar": image_upload(size=(400, 300))}, format="multipart"
        )
        self.assertEqual(res.status_code, 400)

    def test_me_exposes_avatar_url(self):
        before = self.client.get(ME_URL).json()
        self.assertIsNone(before["user"]["avatar_url"])

        self.client.post(AVATAR_URL, {"avatar": image_upload()}, format="multipart")
        after = self.client.get(ME_URL).json()
        self.assertTrue(after["user"]["avatar_url"])
        # Cache-buster present so the 30d nginx cache invalidates on replace.
        self.assertIn("?v=", after["user"]["avatar_url"])

    def test_leaderboard_exposes_avatar_url(self):
        self.client.post(AVATAR_URL, {"avatar": image_upload()}, format="multipart")
        res = self.client.get(LEADERBOARD_URL)
        self.assertEqual(res.status_code, 200, res.content)
        rows = res.json()["top"]
        mine = next((r for r in rows if r["id"] == str(self.user.id)), None)
        self.assertIsNotNone(mine)
        self.assertIn("avatar_url", mine)
        self.assertTrue(mine["avatar_url"])

    def test_delete_clears_avatar(self):
        self.client.post(AVATAR_URL, {"avatar": image_upload()}, format="multipart")
        self.user.refresh_from_db()
        self.assertTrue(self.user.avatar)

        res = self.client.delete(AVATAR_URL)
        self.assertEqual(res.status_code, 204)
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)

    def test_requires_auth(self):
        anon = APIClient()
        res = anon.post(AVATAR_URL, {"avatar": image_upload()}, format="multipart")
        self.assertIn(res.status_code, (401, 403))
