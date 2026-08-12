from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0020_scanned_text_pool"),
    ]

    operations = [
        migrations.AddField(
            model_name="rawtextdonationfile",
            name="page_count",
            field=models.PositiveIntegerField(
                default=1,
                db_comment=(
                    "Billable page count, computed at upload. Exact for PDFs "
                    "(PyMuPDF), a cheap estimate for Word docs, and 1 for images "
                    "(which are scored at a flat per-image rate). Drives raw-text "
                    "leaderboard points; see leaderboard_points.compute_raw_text_points."
                ),
            ),
        ),
    ]
