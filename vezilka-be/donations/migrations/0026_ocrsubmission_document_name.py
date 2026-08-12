from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("donations", "0025_backfill_pending_points"),
    ]

    operations = [
        migrations.AddField(
            model_name="ocrsubmission",
            name="document_name",
            field=models.CharField(
                blank=True,
                default="",
                max_length=255,
                db_comment=(
                    "Original filename of the uploaded document, set on upload; "
                    "shown in the editor (resume) and the /profile list instead of "
                    "the job id."
                ),
            ),
        ),
    ]
