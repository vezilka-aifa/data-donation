"""Audio-duration probing + the /profile submission detail fields.

Covers the two halves of the "More dialog shows blank fields" fix:

1. `compute_audio_duration_seconds` reads a real WAV exactly and degrades to
   None on junk (the recorder ships WAV; the helper must never raise).
2. The audio submit path stamps `audio_duration` server-side, and the
   `/api/users/me/` profile feed now exposes `created_at` / `awarded_points` /
   `rejection_reason` (+ `audio_duration`) for BOTH audio and handwritten -
   the fields the details overlay renders and previously got `undefined`.
"""

import io
import shutil
import tempfile
import wave

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from donations.audio_duration import compute_audio_duration_seconds
from donations.choices import SubmissionStatus
from donations.models import AudioSubmission, HandwrittenSubmission

User = get_user_model()
_MEDIA_TMP = tempfile.mkdtemp(prefix="vezilka-audiodur-test-")


def make_wav_bytes(seconds=3, rate=8000):
    """A valid mono 16-bit PCM WAV of exactly `seconds` seconds."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)  # 16-bit
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * rate * seconds)
    return buf.getvalue()


def wav_upload(seconds=3, name="recording.wav"):
    return SimpleUploadedFile(name, make_wav_bytes(seconds), "audio/wav")


class ComputeAudioDurationTests(TestCase):
    """Unit tests for the probe helper - no DB / HTTP."""

    def test_reads_wav_duration_exactly(self):
        path = tempfile.mktemp(suffix=".wav", dir=_MEDIA_TMP)
        with open(path, "wb") as fh:
            fh.write(make_wav_bytes(seconds=5))
        self.assertEqual(compute_audio_duration_seconds(path), 5)

    def test_junk_bytes_return_none(self):
        path = tempfile.mktemp(suffix=".wav", dir=_MEDIA_TMP)
        with open(path, "wb") as fh:
            fh.write(b"not a real wav at all")
        self.assertIsNone(compute_audio_duration_seconds(path))

    def test_missing_path_and_empty_return_none(self):
        self.assertIsNone(compute_audio_duration_seconds(""))
        self.assertIsNone(compute_audio_duration_seconds(None))
        self.assertIsNone(
            compute_audio_duration_seconds("/no/such/file/here.wav")
        )

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(_MEDIA_TMP, ignore_errors=True)
        super().tearDownClass()


@override_settings(MEDIA_ROOT=_MEDIA_TMP)
class AudioSubmitDurationTests(TestCase):
    def setUp(self):
        cache.clear()  # keep the upload throttle from bleeding across tests
        self.user = User.objects.create_user(
            email="dur@example.com", password="x", username="dur_user",
            first_name="D", last_name="R",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_submit_stamps_audio_duration_server_side(self):
        res = self.client.post(
            "/api/submissions/audio/",
            {
                "audio_file": wav_upload(seconds=4),
                "type_of_text": "user",
                "digital_text": "Здраво свету, ова е тест за времетраење.",
            },
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.data["audio_duration"], 4)
        sub = AudioSubmission.objects.get(id=res.data["id"])
        self.assertEqual(sub.audio_duration, 4)

    def test_client_cannot_assert_duration(self):
        # audio_duration is read-only: a client-sent value is ignored and the
        # server-computed one wins.
        res = self.client.post(
            "/api/submissions/audio/",
            {
                "audio_file": wav_upload(seconds=2),
                "type_of_text": "user",
                "digital_text": "Друг тест со лажно времетраење.",
                "audio_duration": 9999,
            },
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.data["audio_duration"], 2)


@override_settings(MEDIA_ROOT=_MEDIA_TMP)
class ProfileFeedFieldsTests(TestCase):
    """The /profile feed must expose the detail-overlay fields for audio +
    handwritten (the OCR/raw-text/scanned types already had them)."""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(_MEDIA_TMP, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.user = User.objects.create_user(
            email="feed@example.com", password="x", username="feed_user",
            first_name="F", last_name="D",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_audio_entry_exposes_detail_fields(self):
        AudioSubmission.objects.create(
            owner=self.user, status=SubmissionStatus.REJECTED,
            audio_file=wav_upload(seconds=3), digital_text="text",
            awarded_points=7, rejection_reason="не е чисто",
        )
        res = self.client.get("/api/users/me/")
        self.assertEqual(res.status_code, 200, res.content)
        entry = res.data["audio"][0]
        for field in ("created_at", "awarded_points", "rejection_reason",
                      "audio_duration"):
            self.assertIn(field, entry)
        self.assertEqual(entry["awarded_points"], 7)
        self.assertEqual(entry["rejection_reason"], "не е чисто")
        self.assertIsNotNone(entry["created_at"])

    def test_handwritten_entry_exposes_detail_fields(self):
        HandwrittenSubmission.objects.create(
            owner=self.user, status=SubmissionStatus.ACCEPTED,
            image_file=SimpleUploadedFile("hw.png", b"x", "image/png"),
            digital_text="ракопис", awarded_points=5,
        )
        res = self.client.get("/api/users/me/")
        self.assertEqual(res.status_code, 200, res.content)
        entry = res.data["handwritten"][0]
        for field in ("created_at", "awarded_points", "rejection_reason"):
            self.assertIn(field, entry)
        self.assertEqual(entry["awarded_points"], 5)
        self.assertIsNotNone(entry["created_at"])
