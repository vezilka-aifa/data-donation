"""Backfill per-document status for existing raw-text donations.

New RawTextDonationFile.status defaults to 'pending'. For donations an admin (or
the old whole-donation review) already decided, propagate that terminal status to
every document so finalized files aren't re-surfaced for review. Pending
donations need no change (files already default to pending), and donor/reviewer
points stay consistent: a uniform per-file status reproduces the old
whole-donation point sum, so no recompute is needed.

Existing raw_text DonationReview rows are intentionally KEPT (reviewed_file is
NULL - they predate the column); the new per-file dedup ignores NULL-file rows,
so those documents simply become individually reviewable. No point recalculation
is required, which is why this migration imports no app code (apps.get_model
only, per the project's data-migration rule).
"""

from django.db import migrations


def backfill_file_status(apps, schema_editor):
    RawTextDonationFile = apps.get_model("donations", "RawTextDonationFile")
    for terminal in ("accepted", "rejected"):
        RawTextDonationFile.objects.filter(donation__status=terminal).update(
            status=terminal
        )


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0030_raw_text_per_file_review"),
    ]

    operations = [
        migrations.RunPython(backfill_file_status, migrations.RunPython.noop),
    ]
