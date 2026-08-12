from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0017_dedupe_per_owner_per_source_text"),
    ]

    operations = [
        migrations.AddField(
            model_name="ocrsubmission",
            name="owner_ip_hash",
            field=models.CharField(
                blank=True,
                db_comment=(
                    "SHA-256 hex of the submitter's client IP at upload time. Raw "
                    "IP is never persisted (GDPR). Used by the per-IP concurrent-"
                    "submission throttle to count in-flight PROCESSING rows for "
                    "an anonymous actor."
                ),
                db_index=True,
                max_length=64,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="ocrsubmission",
            name="error_message",
            field=models.TextField(
                blank=True,
                db_comment=(
                    "Human-readable failure reason. Set by the task except branch, "
                    "the WorkerLostError signal handler, or the janitor when a "
                    "PROCESSING row is reaped past CELERY_TASK_TIME_LIMIT."
                ),
                null=True,
            ),
        ),
    ]
