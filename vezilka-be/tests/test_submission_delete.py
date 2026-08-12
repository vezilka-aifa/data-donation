"""Owner-initiated deletion of profile submissions (all 5 types).

Verifies: each type deletes (204) with file/side-effect cleanup, points are
recalculated (accepted → revoked), scanned-check pages are released, and
non-owners / anonymous callers are refused. Uses a throwaway MEDIA_ROOT.
"""

import os
import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from donations.choices import (
    ScannedTextCheckStatus,
    ScannedTextDocumentStatus,
    SubmissionStatus,
)
from donations.leaderboard_points import recalculate_user_points
from donations.models import (
    AudioSubmission,
    HandwrittenSubmission,
    HandwrittenSubmissionImage,
    OCRSubmission,
    RawTextDonation,
    RawTextDonationFile,
    ScannedTextCheck,
    ScannedTextDocument,
)

User = get_user_model()
_MEDIA_TMP = tempfile.mkdtemp(prefix="vezilka-del-test-")


def url(kind, pk):
    return f"/api/users/me/submissions/{kind}/{pk}/"


def upload(name="f.png", data=b"bytes", ct="image/png"):
    return SimpleUploadedFile(name, data, content_type=ct)


@override_settings(MEDIA_ROOT=_MEDIA_TMP)
class SubmissionDeleteTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(_MEDIA_TMP, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.user = User.objects.create_user(
            email="del@example.com", password="x", username="del_user",
            first_name="D", last_name="L",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    # ---- happy paths per type -------------------------------------------

    def test_delete_audio_removes_file_and_revokes_points(self):
        sub = AudioSubmission.objects.create(
            owner=self.user, status=SubmissionStatus.ACCEPTED,
            audio_file=upload("a.webm", b"audio", "audio/webm"),
            digital_text="some text", awarded_points=10,
        )
        recalculate_user_points(self.user.id)
        self.user.refresh_from_db()
        self.assertEqual(self.user.audio_points, 10)
        path = sub.audio_file.path
        self.assertTrue(os.path.exists(path))

        res = self.client.delete(url("audio", sub.id))
        self.assertEqual(res.status_code, 204, res.content)
        self.assertFalse(AudioSubmission.objects.filter(pk=sub.id).exists())
        self.assertFalse(os.path.exists(path))
        self.user.refresh_from_db()
        self.assertEqual(self.user.audio_points, 0)
        self.assertEqual(self.user.total_points, 0)

    def test_delete_handwritten_removes_all_image_files(self):
        sub = HandwrittenSubmission.objects.create(
            owner=self.user, status=SubmissionStatus.PENDING,
            image_file=upload("hw.png"), digital_text="txt",
        )
        extra = HandwrittenSubmissionImage.objects.create(
            submission=sub, image_file=upload("hw2.png"), position=1,
        )
        p1, p2 = sub.image_file.path, extra.image_file.path
        self.assertTrue(os.path.exists(p1) and os.path.exists(p2))

        res = self.client.delete(url("handwritten", sub.id))
        self.assertEqual(res.status_code, 204, res.content)
        self.assertFalse(HandwrittenSubmission.objects.filter(pk=sub.id).exists())
        self.assertFalse(os.path.exists(p1))
        self.assertFalse(os.path.exists(p2))

    def test_delete_ocr_removes_submission_directory(self):
        sub = OCRSubmission.objects.create(
            owner=self.user, status=SubmissionStatus.ACCEPTED, page_count=1,
        )
        sub_dir = os.path.join(_MEDIA_TMP, "ocr_submissions", str(sub.id))
        os.makedirs(sub_dir, exist_ok=True)
        with open(os.path.join(sub_dir, "final_searchable.pdf"), "wb") as fh:
            fh.write(b"%PDF-1.4")
        self.assertTrue(os.path.isdir(sub_dir))

        res = self.client.delete(url("ocr", sub.id))
        self.assertEqual(res.status_code, 204, res.content)
        self.assertFalse(OCRSubmission.objects.filter(pk=sub.id).exists())
        self.assertFalse(os.path.exists(sub_dir))

    def test_delete_raw_text_removes_files(self):
        donation = RawTextDonation.objects.create(
            owner=self.user, status=SubmissionStatus.PENDING,
        )
        rf = RawTextDonationFile.objects.create(
            donation=donation, file=upload("doc.pdf", b"%PDF", "application/pdf"),
            original_filename="doc.pdf", mime_type="application/pdf",
            size_bytes=4, position=0,
        )
        path = rf.file.path
        self.assertTrue(os.path.exists(path))

        res = self.client.delete(url("raw_text", donation.id))
        self.assertEqual(res.status_code, 204, res.content)
        self.assertFalse(RawTextDonation.objects.filter(pk=donation.id).exists())
        self.assertFalse(os.path.exists(path))

    def test_delete_active_scanned_check_releases_pages(self):
        doc = ScannedTextDocument.objects.create(
            title="Doc", source_file=upload("src.pdf", b"%PDF", "application/pdf"),
            page_count=3, status=ScannedTextDocumentStatus.READY,
            claimed_page_indices=[0, 1, 2],
        )
        check = ScannedTextCheck.objects.create(
            document=doc, owner=self.user, status=ScannedTextCheckStatus.ACTIVE,
            claimed_page_indices=[0, 1],
            expires_at=timezone.now() + timedelta(hours=1),
        )
        res = self.client.delete(url("scanned_checks", check.id))
        self.assertEqual(res.status_code, 204, res.content)
        self.assertFalse(ScannedTextCheck.objects.filter(pk=check.id).exists())
        doc.refresh_from_db()
        self.assertEqual(doc.claimed_page_indices, [2])

    # ---- guards ----------------------------------------------------------

    def test_other_user_cannot_delete(self):
        other = User.objects.create_user(
            email="o@example.com", password="x", username="other",
            first_name="O", last_name="O",
        )
        sub = AudioSubmission.objects.create(
            owner=other, status=SubmissionStatus.PENDING,
            audio_file=upload("a.webm", b"a", "audio/webm"), digital_text="t",
        )
        res = self.client.delete(url("audio", sub.id))
        self.assertEqual(res.status_code, 404)
        self.assertTrue(AudioSubmission.objects.filter(pk=sub.id).exists())

    def test_anonymous_rejected(self):
        sub = RawTextDonation.objects.create(
            owner=self.user, status=SubmissionStatus.PENDING,
        )
        anon = APIClient()
        res = anon.delete(url("raw_text", sub.id))
        self.assertIn(res.status_code, (401, 403))

    def test_unknown_kind_404(self):
        res = self.client.delete(url("bogus", self.user.id))
        self.assertEqual(res.status_code, 404)
