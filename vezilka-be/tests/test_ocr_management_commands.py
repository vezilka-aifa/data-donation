"""Coverage for the OCR management commands.

The janitor and disk cleanup tasks themselves are unit-tested in
test_ocr_scheduler.py. These tests verify the management-command CLI
wrappers correctly invoke them (and propagate flags / args)."""

import tempfile
from datetime import timedelta
from io import StringIO
from pathlib import Path

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from donations.choices import OCRSubmissionStatus
from donations.models import OCRSubmission


@override_settings(OCR_JANITOR_STUCK_AGE_SECONDS=60)
class OcrJanitorCommandTests(TestCase):
    def test_marks_stale_rows(self):
        stale = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=5,
        )
        OCRSubmission.objects.filter(id=stale.id).update(
            updated_at=timezone.now() - timedelta(seconds=120),
        )

        out = StringIO()
        call_command("ocr_janitor", stdout=out)

        stale.refresh_from_db()
        self.assertEqual(stale.status, OCRSubmissionStatus.FAILED)
        self.assertIn("Marked 1 stale", out.getvalue())
        self.assertNotIn("Pruned", out.getvalue())

    @override_settings(OCR_INTERMEDIATE_RETENTION_DAYS=1)
    def test_cleanup_flag_also_prunes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                sub = OCRSubmission.objects.create(
                    status=OCRSubmissionStatus.FAILED,
                    page_count=5,
                )
                OCRSubmission.objects.filter(id=sub.id).update(
                    updated_at=timezone.now() - timedelta(days=2),
                )
                sub_dir = (
                    Path(tmpdir) / "ocr_submissions" / str(sub.id)
                )
                sub_dir.mkdir(parents=True)
                (sub_dir / "final_searchable.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")

                out = StringIO()
                call_command("ocr_janitor", "--cleanup", stdout=out)

                self.assertIn("Pruned 1", out.getvalue())
                self.assertFalse(sub_dir.exists())


class FixStuckOcrCommandTests(TestCase):
    def test_marks_specified_submission_failed(self):
        sub = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=5,
        )

        out = StringIO()
        call_command("fix_stuck_ocr", str(sub.id), stdout=out)

        sub.refresh_from_db()
        self.assertEqual(sub.status, OCRSubmissionStatus.FAILED)
        self.assertIn("manually marked FAILED", sub.error_message)
        self.assertIn("FAILED", out.getvalue())

    def test_custom_reason_persisted(self):
        sub = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            page_count=5,
        )
        call_command(
            "fix_stuck_ocr",
            str(sub.id),
            "--reason",
            "stuck after host reboot 2026-05-26",
            stdout=StringIO(),
        )
        sub.refresh_from_db()
        self.assertEqual(sub.error_message, "stuck after host reboot 2026-05-26")

    def test_purge_flag_removes_disk_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                sub = OCRSubmission.objects.create(
                    status=OCRSubmissionStatus.PROCESSING,
                    page_count=5,
                )
                sub_dir = Path(tmpdir) / "ocr_submissions" / str(sub.id)
                sub_dir.mkdir(parents=True)
                (sub_dir / "preview.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")

                call_command(
                    "fix_stuck_ocr", str(sub.id), "--purge", stdout=StringIO()
                )

                self.assertFalse(sub_dir.exists())

    def test_unknown_id_raises_command_error(self):
        with self.assertRaises(CommandError):
            call_command(
                "fix_stuck_ocr",
                "00000000-0000-0000-0000-000000000000",
                stdout=StringIO(),
            )
