from django.core.management.base import BaseCommand

from donations.tasks import cleanup_ocr_intermediates, mark_stale_processing_failed


class Command(BaseCommand):
    help = (
        "Run the OCR janitor synchronously. Flips stale PROCESSING rows to "
        "FAILED and (with --cleanup) prunes intermediate files for "
        "COMPLETED/FAILED/CANCELLED submissions past the retention window. "
        "Same logic Celery Beat runs on schedule - useful for one-off ops "
        "after a worker crash storm or for disk-pressure incidents."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--cleanup",
            action="store_true",
            help=(
                "Also prune per-page intermediates / failed submission dirs. "
                "Defaults off so a routine 'unstick rows' invocation doesn't "
                "delete anything from disk."
            ),
        )

    def handle(self, *args, **options):
        marked = mark_stale_processing_failed()
        self.stdout.write(
            self.style.SUCCESS(
                f"Marked {marked} stale PROCESSING row(s) as FAILED."
            )
        )

        if options["cleanup"]:
            pruned = cleanup_ocr_intermediates()
            self.stdout.write(
                self.style.SUCCESS(f"Pruned {pruned} submission director(y/ies).")
            )
