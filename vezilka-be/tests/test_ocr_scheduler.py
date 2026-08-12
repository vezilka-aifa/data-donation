"""Tests for the per-batch OCR scheduler in donations/tasks.py.

The tasks themselves run inline (CELERY_TASK_ALWAYS_EAGER=True in test
settings) so we don't need a live broker. Tesseract is mocked at the
subprocess boundary in tesseract_flow - we test the orchestration, not
the OCR quality.
"""

import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pymupdf as fitz
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from donations.choices import OCRSubmissionStatus
from donations.models import OCRSubmission
from donations.tasks import (
    _append_pages_to_preview_pdf,
    _batch_index_for_end,
    _expected_total_batches,
    _mark_failed,
    _ocr_task_failure_handler,
    cleanup_ocr_intermediates,
    mark_stale_processing_failed,
    ocr_page_batch,
    prepare_ocr_submission,
)


@override_settings(
    OCR_FIRST_BATCH_SIZE=3,
    OCR_BATCH_SIZE=10,
    OCR_TESSERACT_TIMEOUT_SECONDS=120,
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
)
class BatchMathTests(TestCase):
    """Pure-function tests for the batch index helpers - these are the
    monotonic mapping the FE relies on for the progress bar."""

    def test_zero_pages(self):
        self.assertEqual(_expected_total_batches(0), 1)

    def test_one_page(self):
        self.assertEqual(_expected_total_batches(1), 1)
        self.assertEqual(_batch_index_for_end(1, 1), 1)

    def test_first_batch_only(self):
        self.assertEqual(_expected_total_batches(3), 1)
        self.assertEqual(_batch_index_for_end(1, 3), 1)
        self.assertEqual(_batch_index_for_end(3, 3), 1)

    def test_first_plus_one_normal(self):
        # 3 first + 10 normal = 1 + 1 = 2 batches for 13 pages
        self.assertEqual(_expected_total_batches(13), 2)
        self.assertEqual(_batch_index_for_end(3, 13), 1)
        self.assertEqual(_batch_index_for_end(13, 13), 2)

    def test_three_hundred_pages(self):
        # 3 first + ceil(297/10)=30 normal = 31 batches
        self.assertEqual(_expected_total_batches(300), 31)
        self.assertEqual(_batch_index_for_end(3, 300), 1)
        self.assertEqual(_batch_index_for_end(13, 300), 2)
        self.assertEqual(_batch_index_for_end(300, 300), 31)


@override_settings(
    OCR_FIRST_BATCH_SIZE=3,
    OCR_BATCH_SIZE=10,
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
)
class JanitorTests(TestCase):
    """The janitor is the safety net for the WorkerLostError handler.
    Tests it flips a sufficiently-stale PROCESSING row."""

    @override_settings(OCR_JANITOR_STUCK_AGE_SECONDS=60)
    def test_flips_stale_processing_to_failed(self):
        stale = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=10,
        )
        OCRSubmission.objects.filter(id=stale.id).update(
            updated_at=timezone.now() - timedelta(seconds=120)
        )

        count = mark_stale_processing_failed()

        self.assertEqual(count, 1)
        stale.refresh_from_db()
        self.assertEqual(stale.status, OCRSubmissionStatus.FAILED)
        self.assertIn("janitor reaped", stale.error_message)

    @override_settings(OCR_JANITOR_STUCK_AGE_SECONDS=60)
    def test_leaves_fresh_processing_alone(self):
        fresh = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=10,
        )
        # updated_at is auto_now → set to a very recent timestamp
        OCRSubmission.objects.filter(id=fresh.id).update(
            updated_at=timezone.now() - timedelta(seconds=5)
        )

        count = mark_stale_processing_failed()

        self.assertEqual(count, 0)
        fresh.refresh_from_db()
        self.assertEqual(fresh.status, OCRSubmissionStatus.PROCESSING)

    def test_does_not_touch_terminal_statuses(self):
        OCRSubmission.objects.create(status=OCRSubmissionStatus.READY)
        OCRSubmission.objects.create(status=OCRSubmissionStatus.COMPLETED)
        OCRSubmission.objects.create(status=OCRSubmissionStatus.FAILED)
        OCRSubmission.objects.create(status=OCRSubmissionStatus.CANCELLED)

        count = mark_stale_processing_failed()

        self.assertEqual(count, 0)


class WorkerLostHandlerTests(TestCase):
    """task_failure signal coverage for the SIGKILL/OOM path."""

    def test_handler_flips_row_on_worker_lost(self):
        from billiard.exceptions import WorkerLostError

        sub = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=5,
        )

        class _FakeSender:
            name = "donations.tasks.ocr_page_batch"

        _ocr_task_failure_handler(
            sender=_FakeSender(),
            task_id="fake-task-id",
            exception=WorkerLostError("simulated OOM"),
            args=[str(sub.id), 0, 3, "mkd", None],
        )

        sub.refresh_from_db()
        self.assertEqual(sub.status, OCRSubmissionStatus.FAILED)
        self.assertIn("worker lost mid-task", sub.error_message)

    def test_handler_ignores_non_ocr_tasks(self):
        from billiard.exceptions import WorkerLostError

        sub = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=5,
        )

        class _FakeSender:
            name = "authorization.tasks.send_email_confirmation_task"

        _ocr_task_failure_handler(
            sender=_FakeSender(),
            task_id="fake-task-id",
            exception=WorkerLostError("simulated OOM"),
            args=[str(sub.id), 0, 3, "mkd", None],
        )

        sub.refresh_from_db()
        self.assertEqual(sub.status, OCRSubmissionStatus.PROCESSING)

    def test_handler_ignores_non_worker_lost_errors(self):
        sub = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=5,
        )

        class _FakeSender:
            name = "donations.tasks.ocr_page_batch"

        _ocr_task_failure_handler(
            sender=_FakeSender(),
            task_id="fake-task-id",
            exception=RuntimeError("ordinary failure handled by task except"),
            args=[str(sub.id), 0, 3, "mkd", None],
        )

        sub.refresh_from_db()
        self.assertEqual(sub.status, OCRSubmissionStatus.PROCESSING)


class StreamingPreviewPdfTests(TestCase):
    """The streaming preview PDF append is the OOM fix. Test it grows
    page-by-page without loading prior pages into RAM."""

    def test_append_creates_pdf_if_missing(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            preview = tmp / "preview.pdf"
            img_path = tmp / "page_1.png"
            Image.new("RGB", (2480, 3508), "white").save(str(img_path))

            _append_pages_to_preview_pdf(preview, [img_path])

            self.assertTrue(preview.exists())
            with fitz.open(str(preview)) as doc:
                self.assertEqual(doc.page_count, 1)

    def test_append_extends_existing_pdf(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            preview = tmp / "preview.pdf"
            img1 = tmp / "page_1.png"
            img2 = tmp / "page_2.png"
            Image.new("RGB", (2480, 3508), "white").save(str(img1))
            Image.new("RGB", (2480, 3508), "gray").save(str(img2))

            _append_pages_to_preview_pdf(preview, [img1])
            self.assertEqual(_page_count(preview), 1)

            _append_pages_to_preview_pdf(preview, [img2])
            self.assertEqual(_page_count(preview), 2)

    def test_append_atomic_via_tmp_rename(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            preview = tmp / "preview.pdf"
            img = tmp / "page_1.png"
            Image.new("RGB", (2480, 3508), "white").save(str(img))

            _append_pages_to_preview_pdf(preview, [img])

            # No leftover .tmp.pdf after success
            self.assertFalse((tmp / "preview.tmp.pdf").exists())


def _page_count(pdf_path: Path) -> int:
    with fitz.open(str(pdf_path)) as doc:
        return doc.page_count


@override_settings(
    OCR_FIRST_BATCH_SIZE=3,
    OCR_BATCH_SIZE=10,
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
)
class OCRPageBatchIdempotencyTests(TestCase):
    """Per-page idempotency: a redelivered batch whose pages already have
    pages/page_N.json on disk must not re-invoke tesseract."""

    def _make_submission_with_pre_ocr_pages(self, *, page_count: int):
        """Create a submission and pre-write JSON for `page_count` pages
        as if a prior delivery completed them."""
        import tempfile

        media_root = Path(tempfile.mkdtemp(prefix="ocr_test_media_"))
        sub = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=page_count,
            total_batch_count=_expected_total_batches(page_count),
        )
        pages_dir = media_root / "ocr_submissions" / str(sub.id) / "pages"
        pages_dir.mkdir(parents=True, exist_ok=True)
        for i in range(page_count):
            page_num = i + 1
            Image.new("RGB", (2480, 3508), color="white").save(
                str(pages_dir / f"page_{page_num}_standard.png")
            )
            with open(pages_dir / f"page_{page_num}.json", "w") as f:
                json.dump(
                    {"page": page_num, "imageWidth": 2480, "imageHeight": 3508, "words": []},
                    f,
                )
        return sub, media_root

    def test_redelivered_batch_skips_tesseract_for_completed_pages(self):
        sub, media_root = self._make_submission_with_pre_ocr_pages(page_count=3)

        with (
            override_settings(MEDIA_ROOT=str(media_root)),
            patch("donations.tasks.tesseract_debug_hocr") as tess_mock,
        ):
            ocr_page_batch(str(sub.id), 0, 3, "mkd", None)

        # Critical guarantee: tesseract is NOT re-invoked for pages that
        # already have JSON on disk. End-of-batch chain to finalize is
        # fine - that's just the normal completion path firing once the
        # batch confirms all pages exist.
        tess_mock.assert_not_called()


@override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_EAGER_PROPAGATES=True)
class CleanupOcrIntermediatesTests(TestCase):
    """Disk hygiene - only the final searchable PDF survives the
    retention window for COMPLETED jobs; FAILED/CANCELLED dirs are
    nuked entirely."""

    @override_settings(OCR_INTERMEDIATE_RETENTION_DAYS=1)
    def test_completed_keeps_final_pdf_drops_intermediates(self):
        import tempfile

        media_root = Path(tempfile.mkdtemp(prefix="ocr_cleanup_test_"))
        with override_settings(MEDIA_ROOT=str(media_root)):
            sub = OCRSubmission.objects.create(
                status=OCRSubmissionStatus.COMPLETED,
                page_count=2,
            )
            OCRSubmission.objects.filter(id=sub.id).update(
                updated_at=timezone.now() - timedelta(days=2)
            )
            sub_dir = media_root / "ocr_submissions" / str(sub.id)
            sub_dir.mkdir(parents=True)
            (sub_dir / "pages").mkdir()
            (sub_dir / "pages" / "page_1.json").write_text("{}")
            (sub_dir / "preview.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
            (sub_dir / "final_searchable.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")

            cleanup_ocr_intermediates()

            self.assertTrue((sub_dir / "final_searchable.pdf").exists())
            self.assertFalse((sub_dir / "preview.pdf").exists())
            self.assertFalse((sub_dir / "pages").exists())

    @override_settings(OCR_INTERMEDIATE_RETENTION_DAYS=1)
    def test_failed_nukes_entire_dir(self):
        import tempfile

        media_root = Path(tempfile.mkdtemp(prefix="ocr_cleanup_test_"))
        with override_settings(MEDIA_ROOT=str(media_root)):
            sub = OCRSubmission.objects.create(
                status=OCRSubmissionStatus.FAILED,
                page_count=2,
            )
            OCRSubmission.objects.filter(id=sub.id).update(
                updated_at=timezone.now() - timedelta(days=2)
            )
            sub_dir = media_root / "ocr_submissions" / str(sub.id)
            sub_dir.mkdir(parents=True)
            (sub_dir / "final_searchable.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")

            cleanup_ocr_intermediates()

            self.assertFalse(sub_dir.exists())


class PartialJsonMergeTests(TestCase):
    """Regression coverage for the user-edits-during-OCR scenario.

    The worker writes initial_ocr_json; the FE writes latest_ocr_json
    when the user saves an edit. The read side has to merge per-page so
    that user edits survive a subsequent batch boundary write (worker
    advancing initial), and so that new pages from the worker show up
    even when the user has already saved a partial edit.
    """

    def _make(self, initial_pages, latest_pages):
        page_count = max(
            len(initial_pages) if initial_pages is not None else 0,
            len(latest_pages) if latest_pages is not None else 0,
        )
        sub = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=page_count,
        )
        if initial_pages is not None:
            sub.initial_ocr_json = {
                "pageCount": len(initial_pages),
                "pages": initial_pages,
            }
        if latest_pages is not None:
            sub.latest_ocr_json = {
                "pageCount": len(latest_pages),
                "pages": latest_pages,
            }
        sub.save(update_fields=["initial_ocr_json", "latest_ocr_json"])
        return sub

    def _resolve(self, submission, *, since=0):
        from donations.views_ocr import OCRStatusView

        return OCRStatusView._resolve_partial_json(submission, since=since)

    def test_no_initial_no_latest_returns_none_and_zero(self):
        sub = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING, page_count=5
        )
        partial, available = self._resolve(sub)
        self.assertIsNone(partial)
        self.assertEqual(available, 0)

    def test_only_initial_returns_initial(self):
        sub = self._make(
            initial_pages=[{"page": 1, "words": [{"text": "alpha"}]}],
            latest_pages=None,
        )
        merged, available = self._resolve(sub)
        self.assertEqual(available, 1)
        self.assertEqual(len(merged["pages"]), 1)
        self.assertEqual(merged["pages"][0]["words"][0]["text"], "alpha")

    def test_user_edits_preserved_when_worker_adds_pages(self):
        # User edited page 2 and saved (latest has pages 1-2 with edit).
        # Worker has since written pages 1-5 to initial.
        sub = self._make(
            initial_pages=[
                {"page": i + 1, "words": [{"text": f"worker_{i + 1}"}]}
                for i in range(5)
            ],
            latest_pages=[
                {"page": 1, "words": [{"text": "worker_1"}]},
                {"page": 2, "words": [{"text": "USER_EDIT_2"}]},
            ],
        )
        merged, available = self._resolve(sub)
        self.assertEqual(available, 5)
        self.assertEqual(len(merged["pages"]), 5)
        page_2 = next(p for p in merged["pages"] if p["page"] == 2)
        self.assertEqual(page_2["words"][0]["text"], "USER_EDIT_2")
        page_5 = next(p for p in merged["pages"] if p["page"] == 5)
        self.assertEqual(page_5["words"][0]["text"], "worker_5")

    def test_merged_pages_are_sorted(self):
        sub = self._make(
            initial_pages=[
                {"page": 3, "words": []},
                {"page": 4, "words": []},
            ],
            latest_pages=[{"page": 1, "words": []}, {"page": 2, "words": []}],
        )
        merged, available = self._resolve(sub)
        self.assertEqual(available, 4)
        self.assertEqual([p["page"] for p in merged["pages"]], [1, 2, 3, 4])

    def test_since_filters_to_only_newer_pages(self):
        # FE already has pages 1-3 locally and polls with since=3. We
        # should return only pages 4-5, but availablePageCount still
        # reports the global merge total (5).
        sub = self._make(
            initial_pages=[
                {"page": i + 1, "words": [{"text": f"w{i + 1}"}]}
                for i in range(5)
            ],
            latest_pages=None,
        )
        merged, available = self._resolve(sub, since=3)
        self.assertEqual(available, 5)
        self.assertEqual([p["page"] for p in merged["pages"]], [4, 5])

    def test_since_returns_none_partial_when_no_new_pages(self):
        # FE already has everything; should get partial=None but the
        # available count keeps reporting global truth so the FE can
        # detect "nothing new" without inspecting an empty list.
        sub = self._make(
            initial_pages=[
                {"page": 1, "words": []},
                {"page": 2, "words": []},
            ],
            latest_pages=None,
        )
        merged, available = self._resolve(sub, since=2)
        self.assertIsNone(merged)
        self.assertEqual(available, 2)


class MarkFailedTests(TestCase):
    """The _mark_failed funnel is the single place row→FAILED happens.
    Truncation is enforced so a giant traceback can't blow up the TextField
    or audit metadata."""

    def test_truncates_long_messages(self):
        sub = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=1,
        )
        huge = "x" * 10_000
        _mark_failed(sub.id, huge, stage="test")
        sub.refresh_from_db()
        self.assertEqual(sub.status, OCRSubmissionStatus.FAILED)
        self.assertLessEqual(len(sub.error_message), 5000)
