import shutil
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from donations.choices import OCRSubmissionStatus
from donations.models import OCRSubmission
from donations.tasks import _mark_failed


class Command(BaseCommand):
    help = (
        "Force-mark a specific OCRSubmission as FAILED and optionally wipe "
        "its on-disk intermediates. Operator escape hatch for rows the "
        "janitor can't or shouldn't touch (e.g. mid-migration, or before "
        "the janitor's retention window). Use sparingly - prefer the "
        "scheduled janitor for routine cleanup."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "submission_id",
            help="UUID of the OCRSubmission to flip to FAILED.",
        )
        parser.add_argument(
            "--reason",
            default="manually marked FAILED via fix_stuck_ocr",
            help="Free-text reason stored in error_message + audit log.",
        )
        parser.add_argument(
            "--purge",
            action="store_true",
            help=(
                "Also delete media/ocr_submissions/<id>/ from disk. Useful "
                "for jobs that filled disk with intermediates before they "
                "got stuck."
            ),
        )

    def handle(self, *args, **options):
        submission_id = options["submission_id"]
        try:
            submission = OCRSubmission.objects.get(id=submission_id)
        except OCRSubmission.DoesNotExist as exc:
            raise CommandError(
                f"No OCRSubmission with id={submission_id}"
            ) from exc

        previous_status = submission.status
        _mark_failed(
            submission_id,
            options["reason"],
            stage="manual_fix_stuck_ocr",
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"OCRSubmission {submission_id}: {previous_status} → FAILED"
            )
        )

        if options["purge"]:
            sub_dir = (
                Path(settings.MEDIA_ROOT)
                / "ocr_submissions"
                / str(submission_id)
            )
            if sub_dir.exists():
                shutil.rmtree(sub_dir, ignore_errors=True)
                self.stdout.write(
                    self.style.SUCCESS(f"Purged {sub_dir}")
                )
            else:
                self.stdout.write(
                    self.style.WARNING(
                        f"No on-disk directory at {sub_dir}; nothing to purge."
                    )
                )
