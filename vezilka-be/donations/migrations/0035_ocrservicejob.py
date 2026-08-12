import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("donations", "0034_alter_audiosubmission_dialect_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="OcrServiceJob",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "engine_job_id",
                    models.CharField(
                        blank=True,
                        db_comment="Job id returned by the OCR engine; maps this row to engine state.",
                        db_index=True,
                        default="",
                        max_length=64,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("queued", "Queued"),
                            ("processing", "Processing"),
                            ("ready", "Ready"),
                            ("failed", "Failed"),
                        ],
                        db_index=True,
                        default="queued",
                        max_length=16,
                    ),
                ),
                (
                    "requester_label",
                    models.CharField(
                        blank=True,
                        db_comment="Prefix of the shared API key that submitted this, for auditing / quotas.",
                        default="",
                        max_length=64,
                    ),
                ),
                (
                    "document_name",
                    models.CharField(blank=True, default="", max_length=255),
                ),
                ("page_count", models.PositiveIntegerField(default=0)),
                ("processed_page_count", models.PositiveIntegerField(default=0)),
                ("error_message", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True, db_index=True)),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
    ]
