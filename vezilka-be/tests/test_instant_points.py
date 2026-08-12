"""Instant point credit (revocable on reject) + pending_points exposure.

Audio / handwritten / raw-text donations now credit points the moment they are
submitted (status PENDING), not on admin accept; a later REJECT revokes them.
Anonymous donors never score. `/api/users/me/` exposes `pending_points` - the
at-risk subset of `total_points`.
"""

import io
import shutil
import tempfile
import wave

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from donations.choices import SubmissionStatus
from donations.leaderboard_points import sync_audio_submission_points
from donations.models import AudioSubmission, HandwrittenSubmission, RawTextDonation

User = get_user_model()
_MEDIA_TMP = tempfile.mkdtemp(prefix="vezilka-points-test-")


def wav_upload(name="recording.wav"):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 8000)  # 1 second
    return SimpleUploadedFile(name, buf.getvalue(), "audio/wav")


def png_upload(name="scan.png"):
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), "white").save(buf, "PNG")
    return SimpleUploadedFile(name, buf.getvalue(), "image/png")


def pdf_upload(pages=3, name="source.pdf"):
    import fitz  # PyMuPDF

    doc = fitz.open()
    for _ in range(pages):
        doc.new_page()
    data = doc.tobytes()
    doc.close()
    return SimpleUploadedFile(name, data, "application/pdf")


@override_settings(MEDIA_ROOT=_MEDIA_TMP)
class InstantPointsTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(_MEDIA_TMP, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        cache.clear()  # reset upload throttles between tests
        self.user = User.objects.create_user(
            email="pts@example.com", password="x", username="pts_user",
            first_name="P", last_name="S",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def _post_audio(self, text):
        return self.client.post(
            "/api/submissions/audio/",
            {"audio_file": wav_upload(), "type_of_text": "user", "digital_text": text},
            format="multipart",
        )

    def test_audio_credits_points_instantly_as_pending(self):
        res = self._post_audio("еден два три четири пет")  # 5 words → 5 pts
        self.assertEqual(res.status_code, 201, res.content)
        sub = AudioSubmission.objects.get(id=res.data["id"])
        self.assertEqual(sub.status, SubmissionStatus.PENDING)
        self.assertEqual(sub.awarded_points, 5)
        self.user.refresh_from_db()
        self.assertEqual(self.user.total_points, 5)
        self.assertEqual(self.user.audio_points, 5)
        me = self.client.get("/api/users/me/")
        self.assertEqual(me.data["user"]["total_points"], 5)
        self.assertEqual(me.data["user"]["pending_points"], 5)

    def test_audio_image_source_file_scores_flat_like_bulk(self):
        # Self-sourced via an image file, no typed text -> bulk image rate (10).
        res = self.client.post(
            "/api/submissions/audio/",
            {"audio_file": wav_upload(), "type_of_text": "user",
             "source_text_file": png_upload("src.png")},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.content)
        sub = AudioSubmission.objects.get(id=res.data["id"])
        self.assertIsNone(sub.source_text_file_page_count)  # image
        self.assertEqual(sub.awarded_points, 10)
        self.user.refresh_from_db()
        self.assertEqual(self.user.audio_points, 10)

    def test_audio_pdf_source_file_scores_per_page_like_bulk(self):
        res = self.client.post(
            "/api/submissions/audio/",
            {"audio_file": wav_upload(), "type_of_text": "user",
             "source_text_file": pdf_upload(3)},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.content)
        sub = AudioSubmission.objects.get(id=res.data["id"])
        self.assertEqual(sub.source_text_file_page_count, 3)
        self.assertEqual(sub.awarded_points, 30)  # 3 pages * 10

    def test_handwritten_pdf_source_file_scores_per_page_like_bulk(self):
        res = self.client.post(
            "/api/submissions/handwritten/",
            {"image_file": png_upload("hw.png"), "type_of_text": "user",
             "source_text_file": pdf_upload(2)},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.content)
        sub = HandwrittenSubmission.objects.get(id=res.data["id"])
        self.assertEqual(sub.source_text_file_page_count, 2)
        self.assertEqual(sub.awarded_points, 20)  # 2 pages * 10

    def test_dialect_standard_is_accepted(self):
        # The submit overlay's "standard Macedonian?" yes branch sends
        # dialect="standard" - the new Dialect enum value must validate + persist.
        res = self.client.post(
            "/api/submissions/audio/",
            {"audio_file": wav_upload(), "type_of_text": "user",
             "digital_text": "еден два", "dialect": "standard"},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.content)
        sub = AudioSubmission.objects.get(id=res.data["id"])
        self.assertEqual(sub.dialect, "standard")

    def test_reject_revokes_points(self):
        res = self._post_audio("еден два три")  # 3 words
        sub = AudioSubmission.objects.get(id=res.data["id"])
        self.assertEqual(sub.awarded_points, 3)
        # Simulate the admin reject path: status flip + the same sync it runs.
        sub.status = SubmissionStatus.REJECTED
        sub.save(update_fields=["status"])
        sync_audio_submission_points(sub)
        sub.refresh_from_db()
        self.assertEqual(sub.awarded_points, 0)
        self.user.refresh_from_db()
        self.assertEqual(self.user.total_points, 0)
        me = self.client.get("/api/users/me/")
        self.assertEqual(me.data["user"]["pending_points"], 0)

    def test_anonymous_audio_scores_zero(self):
        anon = APIClient()
        res = anon.post(
            "/api/submissions/audio/",
            {"audio_file": wav_upload(), "type_of_text": "user", "digital_text": "збор два"},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.content)
        sub = AudioSubmission.objects.get(id=res.data["id"])
        self.assertIsNone(sub.owner_id)
        self.assertEqual(sub.awarded_points, 0)

    def test_raw_text_credits_and_returns_points(self):
        res = self.client.post(
            "/api/donations/raw-text/", {"files": [png_upload()]}, format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.data["awarded_points"], 10)  # 1 image × 10
        donation = RawTextDonation.objects.get(id=res.data["id"])
        self.assertEqual(donation.status, SubmissionStatus.PENDING)
        self.assertEqual(donation.awarded_points, 10)
        self.user.refresh_from_db()
        self.assertEqual(self.user.raw_text_points, 10)
        me = self.client.get("/api/users/me/")
        self.assertEqual(me.data["user"]["pending_points"], 10)
