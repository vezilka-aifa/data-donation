import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from .choices import OCRSubmissionStatus
from .choices import SubmissionStatus
from .choices import TextAvailabilityStatus
from .leaderboard_points import (
    sync_audio_submission_points,
    sync_handwritten_submission_points,
    sync_ocr_submission_points,
    sync_raw_text_donation_points,
)
from .models import (
    AvailableText,
    AudioSubmission,
    HandwrittenSubmission,
    HandwrittenSubmissionImage,
    OCRSubmission,
    RawTextDonation,
    RawTextDonationFile,
)
from .serializers import HandwrittenSubmissionSerializer
from .text_lifecycle import apply_text_status_from_submission_review

User = get_user_model()


class OCRSubmissionModelDefaultsTests(TestCase):
    def test_progress_and_notification_defaults(self):
        submission = OCRSubmission.objects.create()

        self.assertIsNone(submission.notification_email)
        self.assertEqual(submission.processed_page_count, 0)
        self.assertEqual(submission.completed_batch_count, 0)
        self.assertEqual(submission.total_batch_count, 1)
        self.assertIsNone(submission.completion_email_sent_at)

    @override_settings(OCR_DOWNLOAD_RETENTION_DAYS=10)
    def test_draft_edit_expiry_uses_created_at_for_unfinished_statuses(self):
        submission = OCRSubmission.objects.create(status=OCRSubmissionStatus.READY)
        created_at = timezone.now() - timedelta(days=9)
        OCRSubmission.objects.filter(pk=submission.pk).update(created_at=created_at)
        submission.refresh_from_db()

        self.assertIsNotNone(submission.draft_edit_expires_at)
        self.assertTrue(submission.is_draft_edit_available)

    @override_settings(OCR_DOWNLOAD_RETENTION_DAYS=10)
    def test_draft_edit_expiry_is_unavailable_after_window(self):
        submission = OCRSubmission.objects.create(status=OCRSubmissionStatus.EDITED)
        created_at = timezone.now() - timedelta(days=11)
        OCRSubmission.objects.filter(pk=submission.pk).update(created_at=created_at)
        submission.refresh_from_db()

        self.assertIsNotNone(submission.draft_edit_expires_at)
        self.assertFalse(submission.is_draft_edit_available)

    def test_completed_submission_has_no_draft_edit_window(self):
        submission = OCRSubmission.objects.create(status=OCRSubmissionStatus.COMPLETED)
        self.assertIsNone(submission.draft_edit_expires_at)
        self.assertFalse(submission.is_draft_edit_available)


class LeaderboardPointsTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="leaderboard-user@example.com",
            username="leaderboarduser",
            password="StrongPassword123!",
            first_name="Leader",
            last_name="Board",
        )
        self.other_user = User.objects.create_user(
            email="leaderboard-other@example.com",
            username="leaderboardother",
            password="StrongPassword123!",
            first_name="Other",
            last_name="User",
        )

    @staticmethod
    def _build_ocr_payload(word_count: int):
        return {
            "pageCount": 1,
            "pages": [
                {
                    "page": 1,
                    "words": [{"text": f"word{i}"} for i in range(word_count)],
                }
            ],
        }

    def test_audio_approval_awards_once_and_reversal_removes_points(self):
        # Audio + handwritten award 1 point per word. 4 words → 4 points.
        submission = AudioSubmission.objects.create(
            owner=self.user,
            status=SubmissionStatus.PENDING,
            audio_file="audio_submissions/test.wav",
            digital_text="one two three four",
        )

        submission.status = SubmissionStatus.ACCEPTED
        submission.save(update_fields=["status"])
        sync_audio_submission_points(submission)
        sync_audio_submission_points(submission)

        submission.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(submission.awarded_points, 4)
        self.assertEqual(self.user.audio_points, 4)
        self.assertEqual(self.user.total_points, 4)
        self.assertEqual(self.user.leaderboard_points, 4)

        submission.status = SubmissionStatus.REJECTED
        submission.save(update_fields=["status"])
        sync_audio_submission_points(submission)

        submission.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(submission.awarded_points, 0)
        self.assertEqual(self.user.audio_points, 0)
        self.assertEqual(self.user.total_points, 0)
        self.assertEqual(self.user.leaderboard_points, 0)

    def test_handwritten_approval_awards_once_and_reapproval_is_idempotent(self):
        # Handwritten awards 1 point per word. 3 words → 3 points.
        submission = HandwrittenSubmission.objects.create(
            owner=self.user,
            status=SubmissionStatus.PENDING,
            image_file="handwritten_submissions/test.png",
            type_of_text="user",
            digital_text="one two three",
        )

        submission.status = SubmissionStatus.ACCEPTED
        submission.save(update_fields=["status"])
        sync_handwritten_submission_points(submission)
        sync_handwritten_submission_points(submission)

        submission.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(submission.awarded_points, 3)
        self.assertEqual(self.user.handwritten_points, 3)
        self.assertEqual(self.user.total_points, 3)
        self.assertEqual(self.user.leaderboard_points, 3)

    def test_ocr_points_awarded_on_completed_once_and_reversed_when_not_completed(self):
        # OCR awards 10 points per uploaded page. 3 pages → 30 points.
        submission = OCRSubmission.objects.create(
            owner=self.user,
            status=OCRSubmissionStatus.PROCESSING,
            initial_ocr_json=self._build_ocr_payload(250),
            page_count=3,
        )

        submission.status = OCRSubmissionStatus.COMPLETED
        submission.save(update_fields=["status"])
        sync_ocr_submission_points(submission)
        sync_ocr_submission_points(submission)

        submission.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(submission.awarded_points, 30)
        self.assertEqual(self.user.ocr_points, 30)
        self.assertEqual(self.user.total_points, 30)
        self.assertEqual(self.user.leaderboard_points, 30)

        submission.status = OCRSubmissionStatus.EDITED
        submission.save(update_fields=["status"])
        sync_ocr_submission_points(submission)

        submission.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(submission.awarded_points, 0)
        self.assertEqual(self.user.ocr_points, 0)
        self.assertEqual(self.user.total_points, 0)
        self.assertEqual(self.user.leaderboard_points, 0)

    def test_raw_text_points_score_by_type_and_reverse_on_rejection(self):
        # Unified 10 points per image and per document page. Here: 2 images
        # (20) + a 3-page PDF (30) = 50, awarded only once accepted.
        donation = RawTextDonation.objects.create(
            owner=self.user,
            status=SubmissionStatus.PENDING,
        )
        RawTextDonationFile.objects.create(
            donation=donation,
            file="raw_text_donations/a.png",
            original_filename="a.png",
            mime_type="image/png",
            size_bytes=10,
            page_count=1,
            position=0,
        )
        RawTextDonationFile.objects.create(
            donation=donation,
            file="raw_text_donations/b.jpg",
            original_filename="b.jpg",
            mime_type="image/jpeg",
            size_bytes=10,
            page_count=1,
            position=1,
        )
        RawTextDonationFile.objects.create(
            donation=donation,
            file="raw_text_donations/c.pdf",
            original_filename="c.pdf",
            mime_type="application/pdf",
            size_bytes=10,
            page_count=3,
            position=2,
        )

        donation.status = SubmissionStatus.ACCEPTED
        donation.save(update_fields=["status"])
        sync_raw_text_donation_points(donation)
        sync_raw_text_donation_points(donation)  # idempotent

        donation.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(donation.awarded_points, 50)
        self.assertEqual(self.user.raw_text_points, 50)
        self.assertEqual(self.user.total_points, 50)
        self.assertEqual(self.user.leaderboard_points, 50)

        donation.status = SubmissionStatus.REJECTED
        donation.save(update_fields=["status"])
        sync_raw_text_donation_points(donation)

        donation.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(donation.awarded_points, 0)
        self.assertEqual(self.user.raw_text_points, 0)
        self.assertEqual(self.user.total_points, 0)

    def test_raw_text_points_zero_for_anonymous_donation(self):
        donation = RawTextDonation.objects.create(
            owner=None,
            status=SubmissionStatus.ACCEPTED,
        )
        RawTextDonationFile.objects.create(
            donation=donation,
            file="raw_text_donations/anon.png",
            original_filename="anon.png",
            mime_type="image/png",
            size_bytes=10,
            page_count=1,
            position=0,
        )
        sync_raw_text_donation_points(donation)
        donation.refresh_from_db()
        self.assertEqual(donation.awarded_points, 0)

    def test_leaderboard_response_includes_category_fields_and_sorts_by_total(self):
        # Test intent: a contributor with multiple categories beats a
        # contributor with one. With 5x scaling on audio + handwritten:
        #   user      = 5 words audio  → 5 total
        #   other     = 7 words hw (7) + 2-page OCR (20) → 27 total
        # → other_user ranks first overall, user ranks first on audio.
        user_audio = AudioSubmission.objects.create(
            owner=self.user,
            status=SubmissionStatus.ACCEPTED,
            audio_file="audio_submissions/leaderboard.wav",
            digital_text="one two three four five",
        )
        sync_audio_submission_points(user_audio)

        other_hw = HandwrittenSubmission.objects.create(
            owner=self.other_user,
            status=SubmissionStatus.ACCEPTED,
            image_file="handwritten_submissions/leaderboard.png",
            type_of_text="user",
            digital_text="one two three four five six seven",
        )
        sync_handwritten_submission_points(other_hw)

        other_ocr = OCRSubmission.objects.create(
            owner=self.other_user,
            status=OCRSubmissionStatus.COMPLETED,
            initial_ocr_json=self._build_ocr_payload(301),
            page_count=2,
        )
        sync_ocr_submission_points(other_ocr)

        response = self.client.get(reverse("leaderboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # #86: response shape changed from a bare list to
        # {"top": [...], "viewer": ..., "metric", "limit"}.
        top = response.data["top"]
        self.assertGreaterEqual(len(top), 2)
        self.assertEqual(top[0]["username"], self.other_user.username)
        self.assertEqual(top[0]["rank"], 1)
        self.assertIn("audio_points", top[0])
        self.assertIn("handwritten_points", top[0])
        self.assertIn("ocr_points", top[0])
        self.assertIn("total_points", top[0])
        self.assertIn("leaderboard_points", top[0])
        self.assertEqual(
            top[0]["leaderboard_points"],
            top[0]["total_points"],
        )
        # Anonymous request → no viewer row.
        self.assertIsNone(response.data["viewer"])
        self.assertEqual(response.data["limit"], 20)
        self.assertEqual(response.data["metric"], "total")

        audio_metric_response = self.client.get(
            f"{reverse('leaderboard')}?metric=audio"
        )
        self.assertEqual(audio_metric_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            audio_metric_response.data["top"][0]["username"], self.user.username
        )

    def test_leaderboard_caps_response_at_top_twenty(self):
        # #86: legacy behaviour returned every active user. Now bounded.
        for i in range(25):
            User.objects.create_user(
                email=f"bulk-{i}@example.com",
                username=f"bulkuser{i:02d}",
                password="StrongPassword123!",
                total_points=1000 - i,
            )
        response = self.client.get(reverse("leaderboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["top"]), 20)
        # Ranks are stamped server-side, contiguous from 1.
        self.assertEqual([row["rank"] for row in response.data["top"]], list(range(1, 21)))

    def test_leaderboard_inactive_users_are_excluded(self):
        # #86: is_active=True filter - disabled accounts shouldn't be
        # publicly enumerated via the leaderboard.
        disabled = User.objects.create_user(
            email="disabled@example.com",
            username="disabled-user",
            password="StrongPassword123!",
            total_points=99999,
            is_active=False,
        )
        response = self.client.get(reverse("leaderboard"))
        usernames = [row["username"] for row in response.data["top"]]
        self.assertNotIn(disabled.username, usernames)

    def test_leaderboard_authenticated_user_outside_top_gets_viewer_row(self):
        # #86: authenticated viewer outside the top slice - their row is
        # appended in `viewer` with their TRUE rank (count of higher
        # users + 1), so the "Your position" panel can render.
        # Populate 25 users with higher points than self.user (who has 0).
        for i in range(25):
            User.objects.create_user(
                email=f"better-{i}@example.com",
                username=f"betteruser{i:02d}",
                password="StrongPassword123!",
                total_points=1000 - i,
            )
        self.client.force_authenticate(self.user)
        response = self.client.get(reverse("leaderboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        viewer = response.data["viewer"]
        self.assertIsNotNone(viewer)
        self.assertEqual(viewer["id"], str(self.user.id))
        # 25 better users + 1 = rank 26.
        self.assertEqual(viewer["rank"], 26)
        # Viewer is NOT inside top.
        top_ids = [row["id"] for row in response.data["top"]]
        self.assertNotIn(str(self.user.id), top_ids)

    def test_leaderboard_authenticated_user_inside_top_no_duplicate_viewer(self):
        # #86: if the viewer is already in the top slice, `viewer` is
        # null - the FE renders the "Your position" panel from the
        # existing top entry, no duplication.
        # self.user has 0 points; bump them above the bulk.
        self.user.total_points = 10000
        self.user.save(update_fields=["total_points"])
        for i in range(10):
            User.objects.create_user(
                email=f"weaker-{i}@example.com",
                username=f"weakeruser{i:02d}",
                password="StrongPassword123!",
                total_points=100 - i,
            )
        self.client.force_authenticate(self.user)
        response = self.client.get(reverse("leaderboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["viewer"])
        self.assertEqual(response.data["top"][0]["id"], str(self.user.id))
        self.assertEqual(response.data["top"][0]["rank"], 1)

    def test_owner_reassignment_recalculates_previous_and_new_owner_totals(self):
        # Handwritten awards 5 points per word - 4 words → 20 points.
        submission = HandwrittenSubmission.objects.create(
            owner=self.user,
            status=SubmissionStatus.ACCEPTED,
            image_file="handwritten_submissions/reassign.png",
            type_of_text="user",
            digital_text="one two three four",
        )
        sync_handwritten_submission_points(submission)

        self.user.refresh_from_db()
        self.other_user.refresh_from_db()
        self.assertEqual(self.user.handwritten_points, 20)
        self.assertEqual(self.other_user.handwritten_points, 0)

        previous_owner_id = submission.owner_id
        submission.owner = self.other_user
        submission.save(update_fields=["owner"])
        sync_handwritten_submission_points(
            submission,
            previous_owner_id=previous_owner_id,
        )

        self.user.refresh_from_db()
        self.other_user.refresh_from_db()
        self.assertEqual(self.user.handwritten_points, 0)
        self.assertEqual(self.other_user.handwritten_points, 20)


class OCRDownloadAPITests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="ocr-owner@example.com",
            username="ocrowner",
            password="StrongPassword123!",
            first_name="OCR",
            last_name="Owner",
        )
        self.other_user = User.objects.create_user(
            email="ocr-other@example.com",
            username="ocrother",
            password="StrongPassword123!",
            first_name="OCR",
            last_name="Other",
        )

    @staticmethod
    def _create_final_pdf(tmpdir: str, submission_id):
        pdf_path = (
            Path(tmpdir)
            / "ocr_submissions"
            / str(submission_id)
            / "final_searchable.pdf"
        )
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(b"%PDF-1.4\n")
        return pdf_path

    @staticmethod
    def _create_legacy_single_page_pdf(tmpdir: str, submission_id):
        pdf_path = (
            Path(tmpdir)
            / "ocr_submissions"
            / str(submission_id)
            / "page_1_searchable.pdf"
        )
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(b"%PDF-1.4\n")
        return pdf_path

    @override_settings(OCR_DOWNLOAD_RETENTION_DAYS=10)
    def test_owner_can_download_completed_ocr_within_retention(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                submission = OCRSubmission.objects.create(
                    owner=self.owner,
                    status=OCRSubmissionStatus.COMPLETED,
                    completed_at=timezone.now(),
                )
                self._create_final_pdf(tmpdir, submission.id)

                self.client.force_authenticate(user=self.owner)
                response = self.client.get(
                    reverse("ocr-download", kwargs={"job_id": submission.id})
                )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")

    @override_settings(OCR_DOWNLOAD_RETENTION_DAYS=10)
    def test_owner_can_download_legacy_single_page_artifact(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                submission = OCRSubmission.objects.create(
                    owner=self.owner,
                    status=OCRSubmissionStatus.COMPLETED,
                    completed_at=timezone.now(),
                )
                self._create_legacy_single_page_pdf(tmpdir, submission.id)

                self.client.force_authenticate(user=self.owner)
                response = self.client.get(
                    reverse("ocr-download", kwargs={"job_id": submission.id})
                )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")

    @override_settings(OCR_DOWNLOAD_RETENTION_DAYS=10)
    def test_download_returns_gone_when_retention_expired(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                submission = OCRSubmission.objects.create(
                    owner=self.owner,
                    status=OCRSubmissionStatus.COMPLETED,
                    completed_at=timezone.now() - timedelta(days=11),
                )
                self._create_final_pdf(tmpdir, submission.id)

                self.client.force_authenticate(user=self.owner)
                response = self.client.get(
                    reverse("ocr-download", kwargs={"job_id": submission.id})
                )

        self.assertEqual(response.status_code, status.HTTP_410_GONE)
        self.assertEqual(response.data["error"], "OCR download has expired.")
        self.assertIn("expires_at", response.data)

    def test_non_owner_cannot_download_ocr_artifact(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                submission = OCRSubmission.objects.create(
                    owner=self.owner,
                    status=OCRSubmissionStatus.COMPLETED,
                    completed_at=timezone.now(),
                )
                self._create_final_pdf(tmpdir, submission.id)

                self.client.force_authenticate(user=self.other_user)
                response = self.client.get(
                    reverse("ocr-download", kwargs={"job_id": submission.id})
                )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class OCRJobAccessAPITests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="ocr-access-owner@example.com",
            username="ocraccessowner",
            password="StrongPassword123!",
            first_name="OCR",
            last_name="Owner",
        )
        self.other_user = User.objects.create_user(
            email="ocr-access-other@example.com",
            username="ocraccessother",
            password="StrongPassword123!",
            first_name="OCR",
            last_name="Other",
        )
        self.staff_user = User.objects.create_user(
            email="ocr-access-staff@example.com",
            username="ocraccessstaff",
            password="StrongPassword123!",
            first_name="OCR",
            last_name="Staff",
            is_staff=True,
        )

    @staticmethod
    def _ocr_payload():
        return {"pageCount": 1, "pages": [{"page": 1, "words": []}]}

    def test_authenticated_upload_is_owned_by_request_user(self):
        with patch("donations.views_ocr.prepare_ocr_submission.apply_async") as mock_delay:
            mock_delay.return_value = SimpleNamespace(id="task-owned-upload")
            with tempfile.TemporaryDirectory() as tmpdir:
                with override_settings(MEDIA_ROOT=tmpdir):
                    with patch(
                        "donations.views_ocr.OCR_BASE_DIR",
                        Path(tmpdir) / "ocr_submissions",
                    ):
                        self.client.force_authenticate(user=self.owner)
                        response = self.client.post(
                            reverse("ocr-upload"),
                            {"files": [self._build_image_upload()], "language": "mkd"},
                            format="multipart",
                        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        submission = OCRSubmission.objects.get(id=response.data["jobId"])
        self.assertEqual(submission.owner_id, self.owner.id)

    def _build_image_upload(self, name="owned-upload.png"):
        from io import BytesIO
        from django.core.files.uploadedfile import SimpleUploadedFile

        buf = BytesIO()
        Image.new("RGB", (20, 20), color="white").save(buf, format="PNG")
        buf.seek(0)
        return SimpleUploadedFile(name, buf.read(), content_type="image/png")

    def test_non_owner_cannot_access_owned_ocr_job_routes(self):
        submission = OCRSubmission.objects.create(
            owner=self.owner,
            status=OCRSubmissionStatus.PROCESSING,
            latest_ocr_json=self._ocr_payload(),
        )

        self.client.force_authenticate(user=self.other_user)

        routes = [
            ("get", "ocr-preview", None),
            ("get", "ocr-status", None),
            ("post", "ocr-cancel", {}),
            ("patch", "ocr-update", {"latest_ocr_json": self._ocr_payload()}),
            ("post", "ocr-submit", {"latest_ocr_json": self._ocr_payload()}),
        ]
        for method, route_name, payload in routes:
            url = reverse(route_name, kwargs={"job_id": submission.id})
            request = getattr(self.client, method)
            if payload is None:
                response = request(url)
            else:
                response = request(url, payload, format="json")

            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
            self.assertEqual(
                response.data["error"],
                "You do not have access to this OCR submission.",
            )

        submission.refresh_from_db()
        self.assertEqual(submission.status, OCRSubmissionStatus.PROCESSING)

    def test_anonymous_user_cannot_access_authenticated_users_ocr_job(self):
        submission = OCRSubmission.objects.create(
            owner=self.owner,
            status=OCRSubmissionStatus.READY,
            initial_ocr_json=self._ocr_payload(),
        )

        response = self.client.get(
            reverse("ocr-status", kwargs={"job_id": submission.id})
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_owner_can_access_owned_ocr_job_status(self):
        submission = OCRSubmission.objects.create(
            owner=self.owner,
            status=OCRSubmissionStatus.READY,
            initial_ocr_json=self._ocr_payload(),
        )

        self.client.force_authenticate(user=self.owner)
        response = self.client.get(
            reverse("ocr-status", kwargs={"job_id": submission.id})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "done")

    def test_staff_can_access_owned_ocr_job_status(self):
        submission = OCRSubmission.objects.create(
            owner=self.owner,
            status=OCRSubmissionStatus.READY,
            initial_ocr_json=self._ocr_payload(),
        )

        self.client.force_authenticate(user=self.staff_user)
        response = self.client.get(
            reverse("ocr-status", kwargs={"job_id": submission.id})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "done")

    def test_anonymous_ocr_job_requires_owner_token(self):
        """Anonymous OCR jobs are gated by the X-OCR-Submission-Token header
        minted at upload time. Without it (or with the wrong value), every
        per-job endpoint returns 403. See #15.
        """
        submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            latest_ocr_json=self._ocr_payload(),
            owner_token="a" * 64,
        )

        # No token → 403.
        self.assertEqual(
            self.client.get(
                reverse("ocr-status", kwargs={"job_id": submission.id})
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                reverse("ocr-update", kwargs={"job_id": submission.id}),
                {"latest_ocr_json": {"pageCount": 1, "pages": [{"page": 1, "words": []}]}},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Wrong token → 403 (constant-time comparison).
        self.assertEqual(
            self.client.get(
                reverse("ocr-status", kwargs={"job_id": submission.id}),
                HTTP_X_OCR_SUBMISSION_TOKEN="b" * 64,
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Right token → 200.
        self.assertEqual(
            self.client.get(
                reverse("ocr-status", kwargs={"job_id": submission.id}),
                HTTP_X_OCR_SUBMISSION_TOKEN="a" * 64,
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.patch(
                reverse("ocr-update", kwargs={"job_id": submission.id}),
                {"latest_ocr_json": {"pageCount": 1, "pages": [{"page": 1, "words": []}]}},
                format="json",
                HTTP_X_OCR_SUBMISSION_TOKEN="a" * 64,
            ).status_code,
            status.HTTP_200_OK,
        )

    def test_legacy_anonymous_ocr_job_without_owner_token_is_locked_out(self):
        """Rows created before the owner_token field existed (token is null)
        are not accessible to anyone - they expire on their own 10-day TTL.
        """
        submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            latest_ocr_json=self._ocr_payload(),
            owner_token=None,
        )

        response = self.client.get(
            reverse("ocr-status", kwargs={"job_id": submission.id})
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class HandwrittenSubmissionAPITests(APITestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def _build_image_upload(self, name="handwriting.png", color="white"):
        from io import BytesIO
        from django.core.files.uploadedfile import SimpleUploadedFile

        buf = BytesIO()
        Image.new("RGB", (20, 20), color=color).save(buf, format="PNG")
        buf.seek(0)
        return SimpleUploadedFile(name, buf.read(), content_type="image/png")

    def _build_invalid_upload(self, name="not-image.txt"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        return SimpleUploadedFile(name, b"not-an-image", content_type="text/plain")

    def test_legacy_single_image_submission_still_works(self):
        response = self.client.post(
            reverse("handwritten-submit"),
            {
                "image_file": self._build_image_upload(),
                "type_of_text": "user",
                "digital_text": "My handwritten text",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("image_file", response.data)
        self.assertIn("image_files", response.data)
        self.assertEqual(response.data["image_count"], 1)

        submission = HandwrittenSubmission.objects.get(id=response.data["id"])
        self.assertEqual(submission.images.count(), 1)
        self.assertTrue(response.data["image_file"])

    def test_multi_image_submission_works_and_preserves_order(self):
        image_one = self._build_image_upload("page-1.png", color="white")
        image_two = self._build_image_upload("page-2.png", color="black")

        response = self.client.post(
            reverse("handwritten-submit"),
            {
                "image_files": [image_one, image_two],
                "type_of_text": "user",
                "digital_text": "My handwritten text",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("image_file", response.data)
        self.assertEqual(response.data["image_count"], 2)
        self.assertEqual(len(response.data["image_files"]), 2)

        submission = HandwrittenSubmission.objects.get(id=response.data["id"])
        images = list(
            HandwrittenSubmissionImage.objects.filter(submission=submission).order_by(
                "position"
            )
        )
        self.assertEqual([image.position for image in images], [0, 1])
        self.assertIn("page-1", images[0].image_file.name)
        self.assertIn("page-2", images[1].image_file.name)
        self.assertIn("page-1", submission.image_file.name)

    def test_invalid_image_file_still_returns_validation_error(self):
        response = self.client.post(
            reverse("handwritten-submit"),
            {
                "image_files": [self._build_invalid_upload()],
                "type_of_text": "user",
                "digital_text": "My handwritten text",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(HandwrittenSubmission.objects.count(), 0)
        self.assertEqual(HandwrittenSubmissionImage.objects.count(), 0)

    @override_settings(HANDWRITING_MAX_TOTAL_UPLOAD_SIZE_BYTES=1)
    def test_total_image_size_limit_is_enforced(self):
        response = self.client.post(
            reverse("handwritten-submit"),
            {
                "image_file": self._build_image_upload(),
                "type_of_text": "user",
                "digital_text": "My handwritten text",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("files", response.data)

    @override_settings(HANDWRITING_MAX_IMAGE_COUNT=1)
    def test_image_count_limit_is_enforced(self):
        response = self.client.post(
            reverse("handwritten-submit"),
            {
                "image_files": [
                    self._build_image_upload("too-many-1.png"),
                    self._build_image_upload("too-many-2.png"),
                ],
                "type_of_text": "user",
                "digital_text": "My handwritten text",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("image_files", response.data)

    @override_settings(
        HANDWRITING_UPLOAD_ANON_THROTTLE_RATE="1/minute",
        HANDWRITING_UPLOAD_AUTH_THROTTLE_RATE="1/minute",
    )
    def test_handwriting_upload_is_rate_limited_per_actor(self):
        first = self.client.post(
            reverse("handwritten-submit"),
            {
                "image_file": self._build_image_upload("rate-1.png"),
                "type_of_text": "user",
                "digital_text": "My handwritten text",
            },
            format="multipart",
        )
        second = self.client.post(
            reverse("handwritten-submit"),
            {
                "image_file": self._build_image_upload("rate-2.png"),
                "type_of_text": "user",
                "digital_text": "My handwritten text",
            },
            format="multipart",
        )

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_multi_image_submission_preserves_system_text_behavior(self):
        available_text = AvailableText.objects.create(
            digital_text="System provided text"
        )
        available_text.status = TextAvailabilityStatus.RESERVED
        available_text.reservation_token = "system-token"
        available_text.reserved_at = timezone.now()
        available_text.save(
            update_fields=["status", "reservation_token", "reserved_at", "updated_at"]
        )

        response = self.client.post(
            reverse("handwritten-submit"),
            {
                "image_files": [
                    self._build_image_upload("sys-1.png"),
                    self._build_image_upload("sys-2.png"),
                ],
                "type_of_text": "system",
                "source_digital_text": str(available_text.id),
            },
            HTTP_X_DONATION_RESERVATION_TOKEN="system-token",
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        submission = HandwrittenSubmission.objects.get(id=response.data["id"])
        self.assertEqual(submission.digital_text, available_text.digital_text)
        self.assertEqual(submission.images.count(), 2)

    @patch("donations.serializers.HandwrittenSubmissionImage.objects.bulk_create")
    def test_multi_image_create_is_transactional(self, mock_bulk_create):
        mock_bulk_create.side_effect = RuntimeError("simulated write failure")
        serializer = HandwrittenSubmissionSerializer(
            data={
                "image_files": [
                    self._build_image_upload("tx-1.png"),
                    self._build_image_upload("tx-2.png"),
                ],
                "type_of_text": "user",
                "digital_text": "Transactional text",
            }
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)

        with self.assertRaises(RuntimeError):
            serializer.save(owner=None)

        self.assertEqual(HandwrittenSubmission.objects.count(), 0)
        self.assertEqual(HandwrittenSubmissionImage.objects.count(), 0)


class AudioSubmissionAPITests(APITestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def _build_audio_upload(self, name="audio.webm"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        return SimpleUploadedFile(name, b"audio-bytes", content_type="audio/webm")

    @override_settings(AUDIO_MAX_UPLOAD_SIZE_BYTES=1)
    def test_audio_size_limit_is_enforced(self):
        response = self.client.post(
            reverse("audio-submit"),
            {
                "audio_file": self._build_audio_upload(),
                "digital_text": "Audio text",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("audio_file", response.data)

    def test_audio_upload_rejects_missing_audio_file(self):
        """#88 - pre-fix, a JSON POST without audio_file walked past the
        per-field validate_audio_file (DRF only fires it when the field
        is present). The validate()-level gate catches it now."""
        response = self.client.post(
            reverse("audio-submit"),
            {"digital_text": "Audio text"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("audio_file", response.data)

    def test_audio_upload_rejects_disallowed_extension(self):
        """#88 - `.exe` extension is rejected even with a plausible MIME."""
        from django.core.files.uploadedfile import SimpleUploadedFile

        evil = SimpleUploadedFile(
            "payload.exe", b"audio-bytes", content_type="audio/webm"
        )
        response = self.client.post(
            reverse("audio-submit"),
            {"audio_file": evil, "digital_text": "Audio text"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("audio_file", response.data)

    def test_audio_upload_rejects_disallowed_mime(self):
        """#88 - `application/octet-stream` is rejected even with a
        valid .webm extension. Both extension AND MIME have to be in
        the allowlist."""
        from django.core.files.uploadedfile import SimpleUploadedFile

        blob = SimpleUploadedFile(
            "payload.webm", b"audio-bytes", content_type="application/octet-stream"
        )
        response = self.client.post(
            reverse("audio-submit"),
            {"audio_file": blob, "digital_text": "Audio text"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("audio_file", response.data)

    def test_audio_upload_accepts_webm_with_codecs_param(self):
        """#88 - MediaRecorder ships content_type like
        `audio/webm;codecs=opus`; the gate strips the `;codecs=...`
        param before allowlist lookup."""
        from django.core.files.uploadedfile import SimpleUploadedFile

        webm = SimpleUploadedFile(
            "rec.webm", b"audio-bytes", content_type="audio/webm;codecs=opus"
        )
        response = self.client.post(
            reverse("audio-submit"),
            {"audio_file": webm, "digital_text": "Audio text"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    @override_settings(
        AUDIO_UPLOAD_ANON_THROTTLE_RATE="1/minute",
        AUDIO_UPLOAD_AUTH_THROTTLE_RATE="1/minute",
    )
    def test_audio_upload_is_rate_limited_per_actor(self):
        first = self.client.post(
            reverse("audio-submit"),
            {
                "audio_file": self._build_audio_upload("rate-1.webm"),
                "digital_text": "Audio text",
            },
            format="multipart",
        )
        second = self.client.post(
            reverse("audio-submit"),
            {
                "audio_file": self._build_audio_upload("rate-2.webm"),
                "digital_text": "Audio text",
            },
            format="multipart",
        )

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class PickRandomQueryShapeTests(TestCase):
    """#91 - verify the random-text picker uses count+offset (two
    cheap indexed queries) instead of `ORDER BY RANDOM()` (full table
    scan + sort) and still distributes uniformly across the pool.
    """

    def test_pick_random_does_not_emit_order_by_random(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        for i in range(5):
            AvailableText.objects.create(digital_text=f"Text {i}")
        with CaptureQueriesContext(connection) as ctx:
            AvailableText.objects.pick_random()
        sql_blobs = " ".join(q["sql"].upper() for q in ctx.captured_queries)
        # No "ORDER BY RANDOM()" anywhere.
        self.assertNotIn("ORDER BY RANDOM", sql_blobs)
        # COUNT(*) + the offset select = 2 statements (plus whatever
        # transactional housekeeping the test runner does).
        self.assertGreaterEqual(len(ctx.captured_queries), 1)
        self.assertLessEqual(len(ctx.captured_queries), 3)

    def test_pick_random_distributes_across_pool(self):
        for i in range(10):
            AvailableText.objects.create(digital_text=f"Text {i}")
        seen = set()
        for _ in range(80):
            picked = AvailableText.objects.pick_random()
            seen.add(picked.id)
        # With 80 draws over 10 rows the probability of any single row
        # being skipped is < 1e-5. We assert at least 7/10 unique to
        # leave huge slack for the rare unlucky run while still
        # catching a constant-pick regression.
        self.assertGreaterEqual(len(seen), 7)

    def test_pick_random_raises_when_pool_empty(self):
        from donations.text_lifecycle import NoAvailableTextError

        with self.assertRaises(NoAvailableTextError):
            AvailableText.objects.pick_random()


@unittest.skip(
    "Reservations + per-modality donation lifecycle were unplugged "
    "in the multi-donate refactor. The behaviour is dormant - these "
    "tests stay in-tree until the lifecycle is formally retired."
)
@override_settings(TEXT_RESERVATION_TTL_HOURS=24)
class AvailableTextLifecycleAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="reservation-user@example.com",
            username="reservationuser",
            password="StrongPassword123!",
            first_name="Reserve",
            last_name="User",
        )

    def tearDown(self):
        cache.clear()

    def _build_image_upload(self, name="reservation.png", color="white"):
        from io import BytesIO
        from django.core.files.uploadedfile import SimpleUploadedFile

        buf = BytesIO()
        Image.new("RGB", (20, 20), color=color).save(buf, format="PNG")
        buf.seek(0)
        return SimpleUploadedFile(name, buf.read(), content_type="image/png")

    def _build_audio_upload(self, name="reservation.webm"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        return SimpleUploadedFile(name, b"audio-bytes", content_type="audio/webm")

    def test_random_text_reservation_returns_metadata_and_token(self):
        text = AvailableText.objects.create(digital_text="Reserve me")

        response = self.client.get(reverse("text-random"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], str(text.id))
        self.assertNotIn("reservation_token", response.data)
        # Per #21, the token now comes back in a response header rather than
        # the JSON body.
        self.assertIsNotNone(response.headers.get("X-Donation-Reservation-Token"))
        self.assertIsNotNone(response.data["reservation_expires_at"])
        self.assertEqual(response.data["reservation_ttl_seconds"], 24 * 60 * 60)

        text.refresh_from_db()
        self.assertEqual(text.status, TextAvailabilityStatus.RESERVED)
        self.assertEqual(
            text.reservation_token,
            response.headers["X-Donation-Reservation-Token"],
        )
        self.assertIsNotNone(text.reserved_at)

    @override_settings(
        TEXT_RESERVATION_ANON_THROTTLE_RATE="1/minute",
        TEXT_RESERVATION_AUTH_THROTTLE_RATE="1/minute",
    )
    def test_text_reservation_is_rate_limited_per_actor(self):
        AvailableText.objects.create(digital_text="First text")
        AvailableText.objects.create(digital_text="Second text")

        first = self.client.get(reverse("text-random"))
        second = self.client.get(reverse("text-random"))

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_replace_text_releases_previous_reservation_and_reserves_next(self):
        first = AvailableText.objects.create(digital_text="First text")
        second = AvailableText.objects.create(digital_text="Second text")

        first_response = self.client.get(reverse("text-random"))
        token = first_response.headers["X-Donation-Reservation-Token"]
        reserved_id = first_response.data["id"]
        replacement = second if reserved_id == str(first.id) else first

        second_response = self.client.get(
            f"{reverse('text-random')}?replace_text_id={reserved_id}",
            HTTP_X_DONATION_RESERVATION_TOKEN=token,
        )

        self.assertEqual(second_response.status_code, status.HTTP_200_OK)
        self.assertEqual(second_response.data["id"], str(replacement.id))
        self.assertEqual(
            second_response.headers["X-Donation-Reservation-Token"], token
        )

        first.refresh_from_db()
        second.refresh_from_db()
        previous = first if reserved_id == str(first.id) else second
        previous.refresh_from_db()
        replacement.refresh_from_db()
        self.assertEqual(previous.status, TextAvailabilityStatus.AVAILABLE)
        self.assertIsNone(previous.reservation_token)
        self.assertEqual(replacement.status, TextAvailabilityStatus.RESERVED)
        self.assertEqual(replacement.reservation_token, token)

    def test_replace_text_keeps_previous_reservation_when_no_replacement_exists(self):
        only_text = AvailableText.objects.create(digital_text="Only text")
        first_response = self.client.get(reverse("text-random"))
        token = first_response.headers["X-Donation-Reservation-Token"]

        second_response = self.client.get(
            f"{reverse('text-random')}?replace_text_id={only_text.id}",
            HTTP_X_DONATION_RESERVATION_TOKEN=token,
        )

        self.assertEqual(second_response.status_code, status.HTTP_404_NOT_FOUND)
        only_text.refresh_from_db()
        self.assertEqual(only_text.status, TextAvailabilityStatus.RESERVED)
        self.assertEqual(only_text.reservation_token, token)

    def test_audio_submission_locks_reserved_text_for_pending_review(self):
        text = AvailableText.objects.create(
            digital_text="Audio text",
            status=TextAvailabilityStatus.RESERVED,
            reservation_token="anon-token",
            reserved_at=timezone.now(),
        )

        response = self.client.post(
            reverse("audio-submit"),
            {
                "audio_file": self._build_audio_upload(),
                "digital_text": text.digital_text,
                "source_digital_text": str(text.id),
            },
            HTTP_X_DONATION_RESERVATION_TOKEN="anon-token",
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        text.refresh_from_db()
        self.assertEqual(text.status, TextAvailabilityStatus.LOCKED)

    def test_authenticated_user_can_submit_with_matching_reservation_token(self):
        text = AvailableText.objects.create(
            digital_text="Audio text",
            status=TextAvailabilityStatus.RESERVED,
            reservation_token="shared-token",
            reserved_at=timezone.now(),
        )

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            reverse("audio-submit"),
            {
                "audio_file": self._build_audio_upload("auth-reservation.webm"),
                "digital_text": text.digital_text,
                "source_digital_text": str(text.id),
            },
            HTTP_X_DONATION_RESERVATION_TOKEN="shared-token",
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        text.refresh_from_db()
        self.assertEqual(text.status, TextAvailabilityStatus.LOCKED)

    def test_submission_with_expired_reservation_returns_conflict(self):
        text = AvailableText.objects.create(
            digital_text="Expired reservation text",
            status=TextAvailabilityStatus.RESERVED,
            reservation_token="expired-token",
            reserved_at=timezone.now() - timedelta(hours=25),
        )

        response = self.client.post(
            reverse("handwritten-submit"),
            {
                "image_file": self._build_image_upload(),
                "type_of_text": "system",
                "source_digital_text": str(text.id),
            },
            HTTP_X_DONATION_RESERVATION_TOKEN="expired-token",
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("expired", response.data["detail"].lower())
        text.refresh_from_db()
        self.assertEqual(text.status, TextAvailabilityStatus.AVAILABLE)
        self.assertIsNone(text.reservation_token)

    def test_stale_reservation_management_command_releases_only_reserved_texts(self):
        stale_reserved = AvailableText.objects.create(
            digital_text="stale",
            status=TextAvailabilityStatus.RESERVED,
            reservation_token="stale-token",
            reserved_at=timezone.now() - timedelta(hours=25),
        )
        fresh_reserved = AvailableText.objects.create(
            digital_text="fresh",
            status=TextAvailabilityStatus.RESERVED,
            reservation_token="fresh-token",
            reserved_at=timezone.now() - timedelta(hours=1),
        )
        locked = AvailableText.objects.create(
            digital_text="locked",
            status=TextAvailabilityStatus.LOCKED,
            reservation_token="locked-token",
            reserved_at=timezone.now() - timedelta(hours=25),
        )

        call_command("release_stale_text_reservations")

        stale_reserved.refresh_from_db()
        fresh_reserved.refresh_from_db()
        locked.refresh_from_db()

        self.assertEqual(stale_reserved.status, TextAvailabilityStatus.AVAILABLE)
        self.assertIsNone(stale_reserved.reservation_token)
        self.assertEqual(fresh_reserved.status, TextAvailabilityStatus.RESERVED)
        self.assertEqual(fresh_reserved.reservation_token, "fresh-token")
        self.assertEqual(locked.status, TextAvailabilityStatus.LOCKED)

    def test_submission_review_state_transitions_are_applied(self):
        text = AvailableText.objects.create(
            digital_text="review-text",
            status=TextAvailabilityStatus.LOCKED,
            reservation_token="review-token",
            reserved_at=timezone.now(),
        )

        apply_text_status_from_submission_review(text, SubmissionStatus.ACCEPTED)
        text.refresh_from_db()
        self.assertEqual(text.status, TextAvailabilityStatus.CONSUMED)
        self.assertIsNone(text.reservation_token)

        apply_text_status_from_submission_review(text, SubmissionStatus.REJECTED)
        text.refresh_from_db()
        self.assertEqual(text.status, TextAvailabilityStatus.AVAILABLE)


class OCRUploadAndStatusAPITests(APITestCase):
    # Per #15, anonymous OCR jobs are gated by X-OCR-Submission-Token. The
    # tests in this class predate that contract - they create anonymous
    # fixtures inline and never set/send a token. Rather than touching every
    # fixture, attach a default token at the test client and auto-stamp it
    # on any anon OCRSubmission row via a pre_save signal scoped to setUp /
    # tearDown.
    _OWNER_TOKEN = "a" * 64

    def setUp(self):
        cache.clear()
        self.client.credentials(HTTP_X_OCR_SUBMISSION_TOKEN=self._OWNER_TOKEN)
        from django.db.models.signals import pre_save

        def _fill_owner_token(sender, instance, **_kwargs):
            if instance.owner_id is None and not instance.owner_token:
                instance.owner_token = self._OWNER_TOKEN

        self._owner_token_signal = _fill_owner_token
        pre_save.connect(
            _fill_owner_token,
            sender=OCRSubmission,
            dispatch_uid="ocr-test-owner-token",
            weak=False,
        )

    def tearDown(self):
        from django.db.models.signals import pre_save

        pre_save.disconnect(
            sender=OCRSubmission, dispatch_uid="ocr-test-owner-token"
        )

    def _build_image_upload(self, name="test.png"):
        from io import BytesIO
        from django.core.files.uploadedfile import SimpleUploadedFile

        buf = BytesIO()
        Image.new("RGB", (20, 20), color="white").save(buf, format="PNG")
        buf.seek(0)
        return SimpleUploadedFile(name, buf.read(), content_type="image/png")

    def _build_pdf_upload(self, name="test.pdf"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        # Minimal placeholder bytes are enough because page counting is mocked in this test.
        return SimpleUploadedFile(name, b"%PDF-1.4\n", content_type="application/pdf")

    @patch("donations.views_ocr.prepare_ocr_submission.apply_async")
    def test_upload_still_works_without_notification_email(self, mock_delay):
        mock_delay.return_value = SimpleNamespace(id="task-1")
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                with patch(
                    "donations.views_ocr.OCR_BASE_DIR", Path(tmpdir) / "ocr_submissions"
                ):
                    response = self.client.post(
                        reverse("ocr-upload"),
                        {"files": [self._build_image_upload()], "language": "mkd"},
                        format="multipart",
                    )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        submission = OCRSubmission.objects.get(id=response.data["jobId"])
        self.assertIsNone(submission.notification_email)

    @override_settings(OCR_MAX_TOTAL_UPLOAD_SIZE_BYTES=1)
    def test_upload_rejects_files_over_total_size_limit(self):
        response = self.client.post(
            reverse("ocr-upload"),
            {"files": [self._build_image_upload()], "language": "mkd"},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("files", response.data)

    @override_settings(OCR_ANON_UPLOAD_THROTTLE_RATE="1/minute")
    @patch("donations.views_ocr.prepare_ocr_submission.apply_async")
    def test_anonymous_upload_is_rate_limited_without_notification_email(
        self, mock_delay
    ):
        mock_delay.return_value = SimpleNamespace(id="task-anon-upload-throttle")
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                with patch(
                    "donations.views_ocr.OCR_BASE_DIR", Path(tmpdir) / "ocr_submissions"
                ):
                    first = self.client.post(
                        reverse("ocr-upload"),
                        {"files": [self._build_image_upload("anon-1.png")]},
                        format="multipart",
                    )
                    second = self.client.post(
                        reverse("ocr-upload"),
                        {"files": [self._build_image_upload("anon-2.png")]},
                        format="multipart",
                    )

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    @override_settings(OCR_AUTH_UPLOAD_THROTTLE_RATE="1/minute")
    @patch("donations.views_ocr.prepare_ocr_submission.apply_async")
    def test_authenticated_upload_is_rate_limited_per_user(self, mock_delay):
        mock_delay.return_value = SimpleNamespace(id="task-auth-upload-throttle")
        user = User.objects.create_user(
            email="ocr-auth-throttle@example.com",
            username="ocrauththrottle",
            password="StrongPassword123!",
            first_name="OCR",
            last_name="Throttle",
        )
        self.client.force_authenticate(user=user)

        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                with patch(
                    "donations.views_ocr.OCR_BASE_DIR", Path(tmpdir) / "ocr_submissions"
                ):
                    first = self.client.post(
                        reverse("ocr-upload"),
                        {"files": [self._build_image_upload("auth-1.png")]},
                        format="multipart",
                    )
                    second = self.client.post(
                        reverse("ocr-upload"),
                        {"files": [self._build_image_upload("auth-2.png")]},
                        format="multipart",
                    )

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    @patch("donations.views_ocr.prepare_ocr_submission.apply_async")
    def test_authenticated_upload_auto_fills_notification_email_from_user(
        self, mock_delay
    ):
        """Auth users get the completion email at their account address -
        no opt-in field. Mirrors the FE which doesn't surface an input.
        """
        mock_delay.return_value = SimpleNamespace(id="task-auth-auto-notify")
        user = User.objects.create_user(
            email="recipient@example.com",
            username="ocrautonotify",
            password="StrongPassword123!",
            first_name="Auto",
            last_name="Notify",
        )
        self.client.force_authenticate(user=user)
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                with patch(
                    "donations.views_ocr.OCR_BASE_DIR", Path(tmpdir) / "ocr_submissions"
                ):
                    response = self.client.post(
                        reverse("ocr-upload"),
                        {"files": [self._build_image_upload("auto-notify.png")]},
                        format="multipart",
                    )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        submission = OCRSubmission.objects.get(id=response.data["jobId"])
        self.assertEqual(submission.notification_email, "recipient@example.com")

    @patch("donations.views_ocr.prepare_ocr_submission.apply_async")
    def test_authenticated_upload_skips_notification_when_user_has_no_email(
        self, mock_delay
    ):
        """Meta-no-email users have user.email=None - the auto-fill leaves
        submission.notification_email=None, so the completion task skips
        silently rather than crashing on a missing recipient.
        """
        mock_delay.return_value = SimpleNamespace(id="task-auth-no-email-notify")
        user = User.objects.create_user(
            email=None,
            username="ocrnoemailnotify",
            password=None,
            first_name="No",
            last_name="Email",
        )
        self.client.force_authenticate(user=user)
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                with patch(
                    "donations.views_ocr.OCR_BASE_DIR", Path(tmpdir) / "ocr_submissions"
                ):
                    response = self.client.post(
                        reverse("ocr-upload"),
                        {"files": [self._build_image_upload("no-email-notify.png")]},
                        format="multipart",
                    )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        submission = OCRSubmission.objects.get(id=response.data["jobId"])
        self.assertIsNone(submission.notification_email)

    @patch("donations.views_ocr.prepare_ocr_submission.apply_async")
    def test_anonymous_upload_ignores_notification_email_field(self, mock_delay):
        """Defence in depth: even if a client posts notificationEmail, the
        upload view no longer reads it. Anonymous submissions always get
        notification_email=None so they never trigger a completion email.
        """
        mock_delay.return_value = SimpleNamespace(id="task-anon-ignore-notify")
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                with patch(
                    "donations.views_ocr.OCR_BASE_DIR", Path(tmpdir) / "ocr_submissions"
                ):
                    response = self.client.post(
                        reverse("ocr-upload"),
                        {
                            "files": [self._build_image_upload("anon-with-email.png")],
                            "notificationEmail": "evil@example.com",
                        },
                        format="multipart",
                    )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        submission = OCRSubmission.objects.get(id=response.data["jobId"])
        self.assertIsNone(submission.notification_email)

    @patch("donations.views_ocr.prepare_ocr_submission.apply_async")
    @patch("donations.views_ocr.validate_pdf_bounds")
    def test_pdf_upload_enqueues_prepare_at_high_priority(
        self,
        mock_validate_pdf_bounds,
        mock_apply_async,
    ):
        """Replaces the old large-PDF preprocessing test. Under the
        per-batch scheduler, the upload view is uniform across small/
        large PDFs: it just persists the upload and hands off to
        prepare_ocr_submission at priority=9. No view-level
        rasterisation or preview construction remains."""
        mock_validate_pdf_bounds.return_value = 35
        mock_apply_async.return_value = SimpleNamespace(id="task-pdf-upload")

        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                with patch(
                    "donations.views_ocr.OCR_BASE_DIR", Path(tmpdir) / "ocr_submissions"
                ):
                    response = self.client.post(
                        reverse("ocr-upload"),
                        {
                            "files": [self._build_pdf_upload("large.pdf")],
                            "language": "mkd",
                        },
                        format="multipart",
                    )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        submission = OCRSubmission.objects.get(id=response.data["jobId"])
        self.assertEqual(submission.page_count, 35)
        self.assertEqual(mock_apply_async.call_count, 1)
        call = mock_apply_async.call_args
        self.assertEqual(call.kwargs["args"][0], str(submission.id))
        self.assertEqual(len(call.kwargs["args"][1]), 1)
        self.assertTrue(call.kwargs["args"][1][0].endswith(".pdf"))
        self.assertEqual(call.kwargs["args"][2], "mkd")
        self.assertEqual(call.kwargs["priority"], 9)

    def test_status_includes_additive_progress_fields(self):
        submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=12,
            processed_page_count=3,
            total_batch_count=4,
            completed_batch_count=1,
        )

        response = self.client.get(
            reverse("ocr-status", kwargs={"job_id": submission.id})
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "processing")
        self.assertEqual(response.data["pageCount"], 12)
        self.assertEqual(response.data["processedPageCount"], 3)
        self.assertEqual(response.data["totalBatchCount"], 4)
        self.assertEqual(response.data["completedBatchCount"], 1)
        self.assertIn("editExpiresAt", response.data)
        self.assertTrue(response.data["isEditAvailable"])

    @override_settings(OCR_STATUS_THROTTLE_RATE="1/minute")
    def test_status_polling_is_rate_limited_per_job_and_actor(self):
        first_submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING
        )
        second_submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING
        )

        first = self.client.get(
            reverse("ocr-status", kwargs={"job_id": first_submission.id})
        )
        second = self.client.get(
            reverse("ocr-status", kwargs={"job_id": first_submission.id})
        )
        different_job = self.client.get(
            reverse("ocr-status", kwargs={"job_id": second_submission.id})
        )

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(different_job.status_code, status.HTTP_200_OK)

    def test_done_status_keeps_json_and_adds_progress_fields(self):
        payload = {"pageCount": 1, "pages": [{"page": 1, "words": []}]}
        submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.READY,
            initial_ocr_json=payload,
            latest_ocr_json=payload,
            page_count=1,
            processed_page_count=1,
            total_batch_count=1,
            completed_batch_count=1,
        )

        response = self.client.get(
            reverse("ocr-status", kwargs={"job_id": submission.id})
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "done")
        self.assertEqual(response.data["json"], payload)
        self.assertEqual(response.data["pageCount"], 1)
        self.assertEqual(response.data["processedPageCount"], 1)
        self.assertEqual(response.data["totalBatchCount"], 1)
        self.assertEqual(response.data["completedBatchCount"], 1)
        self.assertIn("editExpiresAt", response.data)
        self.assertTrue(response.data["isEditAvailable"])

    @override_settings(OCR_DOWNLOAD_RETENTION_DAYS=10)
    def test_status_returns_410_for_expired_unfinished_draft(self):
        submission = OCRSubmission.objects.create(status=OCRSubmissionStatus.EDITED)
        OCRSubmission.objects.filter(pk=submission.pk).update(
            created_at=timezone.now() - timedelta(days=11)
        )

        response = self.client.get(
            reverse("ocr-status", kwargs={"job_id": submission.id})
        )
        self.assertEqual(response.status_code, status.HTTP_410_GONE)
        self.assertEqual(response.data["error"], "OCR draft has expired.")
        self.assertIn("expires_at", response.data)

    def test_processing_status_exposes_partial_metadata_and_optional_json(self):
        partial = {
            "pageCount": 5,
            "pages": [
                {"page": 1, "words": []},
                {"page": 2, "words": []},
            ],
        }
        submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=5,
            processed_page_count=2,
            total_batch_count=1,
            completed_batch_count=0,
            latest_ocr_json=partial,
        )

        base_url = reverse("ocr-status", kwargs={"job_id": submission.id})
        response = self.client.get(base_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["availablePageCount"], 2)
        self.assertTrue(response.data["partialJsonAvailable"])
        self.assertNotIn("partialJson", response.data)

        with_partial_json = self.client.get(f"{base_url}?includePartialJson=1")
        self.assertEqual(with_partial_json.status_code, status.HTTP_200_OK)
        self.assertIn("partialJson", with_partial_json.data)
        self.assertEqual(len(with_partial_json.data["partialJson"]["pages"]), 2)

    @patch("donations.views_ocr.current_app.control.revoke")
    def test_cancel_processing_job_sets_cancelled_and_revokes_task(self, mock_revoke):
        submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            celery_task_id="task-123",
            page_count=12,
            processed_page_count=4,
            total_batch_count=2,
            completed_batch_count=0,
        )

        response = self.client.post(
            reverse("ocr-cancel", kwargs={"job_id": submission.id}),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "cancelled")
        submission.refresh_from_db()
        self.assertEqual(submission.status, OCRSubmissionStatus.CANCELLED)
        mock_revoke.assert_called_once_with("task-123", terminate=True)

    def test_status_returns_cancelled_payload(self):
        submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.CANCELLED,
            page_count=10,
            processed_page_count=3,
            total_batch_count=3,
            completed_batch_count=1,
        )

        response = self.client.get(
            reverse("ocr-status", kwargs={"job_id": submission.id})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "cancelled")
        self.assertEqual(response.data["pageCount"], 10)
        self.assertEqual(response.data["processedPageCount"], 3)
        self.assertEqual(response.data["totalBatchCount"], 3)
        self.assertEqual(response.data["completedBatchCount"], 1)

    def test_submit_is_rejected_for_cancelled_job(self):
        submission = OCRSubmission.objects.create(status=OCRSubmissionStatus.CANCELLED)
        response = self.client.post(
            reverse("ocr-submit", kwargs={"job_id": submission.id}),
            {"latest_ocr_json": {"pageCount": 0, "pages": []}},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"], "OCR job has been cancelled.")

    @override_settings(OCR_UPDATE_THROTTLE_RATE="1/minute")
    def test_update_is_rate_limited_per_job_and_actor(self):
        first_submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING
        )
        second_submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING
        )

        payload = {"latest_ocr_json": {"pageCount": 0, "pages": []}}
        first = self.client.patch(
            reverse("ocr-update", kwargs={"job_id": first_submission.id}),
            payload,
            format="json",
        )
        second = self.client.patch(
            reverse("ocr-update", kwargs={"job_id": first_submission.id}),
            payload,
            format="json",
        )
        different_job = self.client.patch(
            reverse("ocr-update", kwargs={"job_id": second_submission.id}),
            payload,
            format="json",
        )

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(different_job.status_code, status.HTTP_200_OK)

    @override_settings(OCR_SUBMIT_THROTTLE_RATE="1/minute")
    def test_submit_is_rate_limited_per_actor(self):
        first_submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.CANCELLED
        )
        second_submission = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.CANCELLED
        )

        payload = {"latest_ocr_json": {"pageCount": 0, "pages": []}}
        first = self.client.post(
            reverse("ocr-submit", kwargs={"job_id": first_submission.id}),
            payload,
            format="json",
        )
        second = self.client.post(
            reverse("ocr-submit", kwargs={"job_id": second_submission.id}),
            payload,
            format="json",
        )

        self.assertEqual(first.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    @override_settings(OCR_DOWNLOAD_RETENTION_DAYS=10)
    def test_update_is_rejected_for_expired_unfinished_draft(self):
        submission = OCRSubmission.objects.create(status=OCRSubmissionStatus.READY)
        OCRSubmission.objects.filter(pk=submission.pk).update(
            created_at=timezone.now() - timedelta(days=11)
        )

        response = self.client.patch(
            reverse("ocr-update", kwargs={"job_id": submission.id}),
            {"latest_ocr_json": {"pageCount": 0, "pages": []}},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_410_GONE)
        self.assertEqual(response.data["error"], "OCR draft has expired.")
        self.assertIn("expires_at", response.data)

    @override_settings(OCR_DOWNLOAD_RETENTION_DAYS=10)
    def test_submit_is_rejected_for_expired_unfinished_draft(self):
        submission = OCRSubmission.objects.create(status=OCRSubmissionStatus.EDITED)
        OCRSubmission.objects.filter(pk=submission.pk).update(
            created_at=timezone.now() - timedelta(days=11)
        )

        response = self.client.post(
            reverse("ocr-submit", kwargs={"job_id": submission.id}),
            {"latest_ocr_json": {"pageCount": 0, "pages": []}},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_410_GONE)
        self.assertEqual(response.data["error"], "OCR draft has expired.")
        self.assertIn("expires_at", response.data)



class DroppedTextDetailRouteTests(APITestCase):
    """Regression for #84 - the `texts/<uuid:key>/` route used to map to
    `AvailableTextDetailView.as_view()` but the view's `get()` took no
    `key` kwarg, so the resolver passed `key=` and the call raised TypeError
    → unhandled 500 on any anonymous GET. Route now removed; path
    resolves to a stock 404."""

    def test_per_uuid_text_route_is_unrouted(self):
        import uuid as _uuid

        response = self.client.get(f"/api/texts/{_uuid.uuid4()}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_random_text_route_still_works(self):
        AvailableText.objects.create(digital_text="Hello world.")
        response = self.client.get("/api/texts/random/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class DuplicateSubmissionPreventionTests(APITestCase):
    """Regression for #85 - a donor was previously able to POST the same
    `source_digital_text` to /api/submissions/{handwritten,audio}/ an
    unlimited number of times, padding their leaderboard ranking. Now
    constrained at TWO layers:

    1. Serializer pre-check (friendly 400 with Macedonian message).
    2. Partial UniqueConstraint on (owner, source_digital_text) where
       owner IS NOT NULL AND source_digital_text IS NOT NULL AND
       status IN (PENDING, ACCEPTED). REJECTED rows are excluded so a
       donor whose first attempt was rejected can retry.

    Anonymous donors (owner=NULL) and self-text submissions
    (source_digital_text=NULL) are intentionally not constrained - anon
    donors don't earn points, and self-text has no shared identity to
    de-dup against.
    """

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="donor@example.com",
            username="donor",
            password="StrongPassword123!",
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            username="other",
            password="StrongPassword123!",
        )
        self.text = AvailableText.objects.create(
            digital_text="Source text shared across donations."
        )
        self.other_text = AvailableText.objects.create(
            digital_text="A different source text."
        )

    def tearDown(self):
        cache.clear()

    def _build_image_upload(self, name="hand.png"):
        from io import BytesIO
        from django.core.files.uploadedfile import SimpleUploadedFile

        buf = BytesIO()
        Image.new("RGB", (20, 20), color="white").save(buf, format="PNG")
        buf.seek(0)
        return SimpleUploadedFile(name, buf.read(), content_type="image/png")

    def _build_audio_upload(self, name="audio.webm"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        return SimpleUploadedFile(name, b"audio-bytes", content_type="audio/webm")

    def _post_handwritten(self, file_name="hand.png"):
        return self.client.post(
            reverse("handwritten-submit"),
            {
                "image_file": self._build_image_upload(file_name),
                "type_of_text": "system",
                "source_digital_text": str(self.text.id),
            },
            format="multipart",
        )

    def _post_audio(self, file_name="audio.webm"):
        return self.client.post(
            reverse("audio-submit"),
            {
                "audio_file": self._build_audio_upload(file_name),
                "type_of_text": "system",
                "source_digital_text": str(self.text.id),
            },
            format="multipart",
        )

    @override_settings(
        HANDWRITING_UPLOAD_ANON_THROTTLE_RATE="100/minute",
        HANDWRITING_UPLOAD_AUTH_THROTTLE_RATE="100/minute",
    )
    def test_authenticated_donor_cannot_handwrite_same_text_twice(self):
        self.client.force_authenticate(self.user)
        first = self._post_handwritten("first.png")
        second = self._post_handwritten("second.png")

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("source_digital_text", second.data)
        # Macedonian friendly message, not a 500.
        self.assertIn(
            "Веќе сте поднеле донација",
            str(second.data["source_digital_text"]),
        )
        self.assertEqual(
            HandwrittenSubmission.objects.filter(
                owner=self.user, source_digital_text=self.text
            ).count(),
            1,
        )

    @override_settings(
        AUDIO_UPLOAD_ANON_THROTTLE_RATE="100/minute",
        AUDIO_UPLOAD_AUTH_THROTTLE_RATE="100/minute",
    )
    def test_authenticated_donor_cannot_audio_record_same_text_twice(self):
        self.client.force_authenticate(self.user)
        first = self._post_audio("first.webm")
        second = self._post_audio("second.webm")

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("source_digital_text", second.data)
        self.assertEqual(
            AudioSubmission.objects.filter(
                owner=self.user, source_digital_text=self.text
            ).count(),
            1,
        )

    @override_settings(
        HANDWRITING_UPLOAD_ANON_THROTTLE_RATE="100/minute",
        HANDWRITING_UPLOAD_AUTH_THROTTLE_RATE="100/minute",
    )
    def test_handwriting_and_audio_of_same_text_are_independent(self):
        # The constraint is per-table / per-modality. Donating the same
        # text in audio AND handwriting is allowed (different submission
        # types).
        self.client.force_authenticate(self.user)
        hand = self._post_handwritten()
        audio = self._post_audio()
        self.assertEqual(hand.status_code, status.HTTP_201_CREATED)
        self.assertEqual(audio.status_code, status.HTTP_201_CREATED)

    @override_settings(
        HANDWRITING_UPLOAD_ANON_THROTTLE_RATE="100/minute",
        HANDWRITING_UPLOAD_AUTH_THROTTLE_RATE="100/minute",
    )
    def test_different_donors_can_each_submit_same_text(self):
        # Constraint is per-donor, not per-text. Donor A and donor B can
        # both donate text X.
        self.client.force_authenticate(self.user)
        r1 = self._post_handwritten("a.png")
        self.client.force_authenticate(self.other_user)
        r2 = self._post_handwritten("b.png")
        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)

    @override_settings(
        HANDWRITING_UPLOAD_ANON_THROTTLE_RATE="100/minute",
        HANDWRITING_UPLOAD_AUTH_THROTTLE_RATE="100/minute",
    )
    def test_anonymous_donor_can_submit_same_text_twice(self):
        # owner=NULL rows are NOT constrained (no durable identity to
        # de-dup against, and anon donors don't earn leaderboard points).
        first = self._post_handwritten("anon-1.png")
        second = self._post_handwritten("anon-2.png")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)

    @override_settings(
        HANDWRITING_UPLOAD_ANON_THROTTLE_RATE="100/minute",
        HANDWRITING_UPLOAD_AUTH_THROTTLE_RATE="100/minute",
    )
    def test_rejected_first_attempt_allows_retry(self):
        # The partial constraint excludes REJECTED - a donor whose first
        # attempt was rejected (bad photo, etc.) must be able to retry.
        self.client.force_authenticate(self.user)
        first = self._post_handwritten("rejected.png")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)

        submission = HandwrittenSubmission.objects.get(id=first.data["id"])
        submission.status = SubmissionStatus.REJECTED
        submission.save(update_fields=["status"])

        retry = self._post_handwritten("retry.png")
        self.assertEqual(retry.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            HandwrittenSubmission.objects.filter(
                owner=self.user, source_digital_text=self.text
            ).count(),
            2,
        )

    def test_db_partial_unique_constraint_blocks_orm_bypass(self):
        # Defense in depth: even if the serializer guard regresses, the
        # partial unique index on (owner, source_digital_text) WHERE
        # status in (pending, accepted) raises IntegrityError on the
        # second insert.
        from django.db import IntegrityError, transaction

        HandwrittenSubmission.objects.create(
            owner=self.user,
            source_digital_text=self.text,
            image_file="handwritten_submissions/x.png",
            digital_text=self.text.digital_text,
            type_of_text="system",
            character_length=len(self.text.digital_text),
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                HandwrittenSubmission.objects.create(
                    owner=self.user,
                    source_digital_text=self.text,
                    image_file="handwritten_submissions/y.png",
                    digital_text=self.text.digital_text,
                    type_of_text="system",
                    character_length=len(self.text.digital_text),
                )
