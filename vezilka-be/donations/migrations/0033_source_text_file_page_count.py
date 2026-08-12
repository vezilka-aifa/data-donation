"""Persist the page count of a self-uploaded source_text_file so it can drive a
per-page donation reward (same rates as raw-text bulk donations). Additive,
nullable - no data backfill."""

from django.db import migrations, models

_FIELD = dict(
    null=True,
    blank=True,
    db_comment=(
        "Pages in the uploaded source_text_file (PyMuPDF for PDF; null for "
        "images, which score as a single image). Drives the per-page donation "
        "reward, mirroring raw-text bulk donations."
    ),
)


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0032_rename_not_nsfw_question"),
    ]

    operations = [
        migrations.AddField(
            model_name="handwrittensubmission",
            name="source_text_file_page_count",
            field=models.PositiveIntegerField(**_FIELD),
        ),
        migrations.AddField(
            model_name="audiosubmission",
            name="source_text_file_page_count",
            field=models.PositiveIntegerField(**_FIELD),
        ),
    ]
