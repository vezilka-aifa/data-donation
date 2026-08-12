import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from donations.choices import TextAvailabilityStatus
from donations.models import AvailableText


class Command(BaseCommand):
    help = (
        "Bulk-load AvailableText rows from a JSONL file. Each line must be a JSON "
        "object with at least a 'digital_text' field. Existing texts (exact match) "
        "are skipped, so the command is safe to re-run."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "path",
            help="Path to JSONL file (one record per line with 'digital_text').",
        )
        parser.add_argument(
            "--min-len",
            type=int,
            default=200,
            help="Reject records shorter than this. Default: 200.",
        )
        parser.add_argument(
            "--max-len",
            type=int,
            default=380,
            help="Reject records longer than this. Default: 380.",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=500,
            help="bulk_create batch size. Default: 500.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Parse, validate, dedupe - report counts without writing.",
        )
        parser.add_argument(
            "--book",
            default=None,
            help="Book/work attribution stored on every loaded text (source_book).",
        )

    def handle(self, *args, **options):
        path = Path(options["path"])
        if not path.exists():
            raise CommandError(f"File not found: {path}")

        min_len = options["min_len"]
        max_len = options["max_len"]
        batch_size = options["batch_size"]
        dry_run = options["dry_run"]

        parsed = 0
        rejected_length = 0
        rejected_format = 0
        records: list[str] = []
        with path.open("r", encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                parsed += 1
                try:
                    obj = json.loads(line)
                    text = obj["digital_text"].strip()
                except (json.JSONDecodeError, KeyError, AttributeError):
                    rejected_format += 1
                    continue
                if not (min_len <= len(text) <= max_len):
                    rejected_length += 1
                    continue
                records.append(text)

        unique_in_file = list(dict.fromkeys(records))
        dupes_in_file = len(records) - len(unique_in_file)

        existing = set(
            AvailableText.objects.filter(digital_text__in=unique_in_file).values_list(
                "digital_text", flat=True
            )
        )
        to_insert = [t for t in unique_in_file if t not in existing]

        self.stdout.write(f"Parsed lines:           {parsed}")
        self.stdout.write(f"Rejected (format):      {rejected_format}")
        self.stdout.write(f"Rejected (length):      {rejected_length}")
        self.stdout.write(f"Duplicates within file: {dupes_in_file}")
        self.stdout.write(f"Already in DB:          {len(existing)}")
        self.stdout.write(f"Will insert:            {len(to_insert)}")

        if dry_run:
            self.stdout.write(self.style.WARNING("Dry run - no rows written."))
            return

        if not to_insert:
            self.stdout.write(self.style.SUCCESS("Nothing to insert."))
            return

        book = options["book"] or None
        objs = [
            AvailableText(
                digital_text=t,
                character_length=len(t),
                status=TextAvailabilityStatus.AVAILABLE,
                source_book=book,
            )
            for t in to_insert
        ]
        with transaction.atomic():
            AvailableText.objects.bulk_create(objs, batch_size=batch_size)
        self.stdout.write(
            self.style.SUCCESS(f"Inserted {len(objs)} AvailableText rows.")
        )
