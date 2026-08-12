import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase, override_settings
from PIL import Image

from donations.choices import OCRSubmissionStatus
from donations.models import OCRSubmission
from donations.ocr_engine_client import RemoteOCRError
from donations.tasks import _expected_total_batches, ocr_page_batch


@override_settings(
    OCR_RECOGNITION_BACKEND="remote",
    OCR_FIRST_BATCH_SIZE=1,
    OCR_BATCH_SIZE=1,
    OCR_NORMAL_PRIORITY=5,
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
)
class RemoteOcrPipelineTests(TestCase):
    def test_batch_uses_remote_recognizer_and_bypasses_tesseract(self):
        with tempfile.TemporaryDirectory() as media_root:
            submission = OCRSubmission.objects.create(
                status=OCRSubmissionStatus.PROCESSING,
                page_count=2,
                total_batch_count=_expected_total_batches(2),
            )
            pages_dir = (
                Path(media_root)
                / "ocr_submissions"
                / str(submission.id)
                / "pages"
            )
            pages_dir.mkdir(parents=True)
            standard_page = pages_dir / "page_1_standard.png"
            raw_page = pages_dir / "page_1.png"
            Image.new("RGB", (20, 20), "white").save(raw_page)
            Image.new("RGB", (20, 20), "white").save(standard_page)
            remote_result = {
                "page": 1,
                "imageWidth": 2480,
                "imageHeight": 3508,
                "words": [],
            }

            with (
                override_settings(MEDIA_ROOT=media_root),
                patch(
                    "donations.tasks.recognize_remote_page",
                    return_value=remote_result,
                ) as remote,
                patch("donations.tasks.tesseract_debug_hocr") as tesseract,
                patch("donations.tasks._append_pages_to_preview_pdf"),
                patch("donations.tasks.ocr_page_batch.apply_async") as next_batch,
            ):
                next_batch.return_value.id = "next-batch-id"
                ocr_page_batch(str(submission.id), 0, 1, "mkd", None)

            remote.assert_called_once()
            tesseract.assert_not_called()
            saved = json.loads(
                (pages_dir / "page_1.json").read_text(encoding="utf-8")
            )
            self.assertEqual(saved, remote_result)
            submission.refresh_from_db()
            self.assertEqual(submission.processed_page_count, 1)
            self.assertEqual(submission.celery_task_id, "next-batch-id")

    def test_transient_remote_failure_does_not_mark_submission_terminal(self):
        with tempfile.TemporaryDirectory() as media_root:
            submission = OCRSubmission.objects.create(
                status=OCRSubmissionStatus.PROCESSING,
                page_count=1,
                total_batch_count=1,
            )
            pages_dir = (
                Path(media_root)
                / "ocr_submissions"
                / str(submission.id)
                / "pages"
            )
            pages_dir.mkdir(parents=True)
            Image.new("RGB", (20, 20), "white").save(
                pages_dir / "page_1.png"
            )
            Image.new("RGB", (20, 20), "white").save(
                pages_dir / "page_1_standard.png"
            )

            with (
                override_settings(MEDIA_ROOT=media_root),
                patch(
                    "donations.tasks.recognize_remote_page",
                    side_effect=RemoteOCRError("engine offline"),
                ),
            ):
                with self.assertRaisesRegex(
                    RemoteOCRError,
                    "engine offline",
                ):
                    ocr_page_batch(
                        str(submission.id),
                        0,
                        1,
                        "mkd",
                        None,
                    )

            submission.refresh_from_db()
            self.assertEqual(
                submission.status,
                OCRSubmissionStatus.PROCESSING,
            )
