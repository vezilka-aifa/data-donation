from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.db import migrations, models


def _reset_test_lifecycle_state(apps, schema_editor):
    """Reset all AvailableText rows to a clean AVAILABLE state.

    The platform has only been exercised by internal testing so far; there
    are no real-user donations to preserve. Clears reservations, any
    existing CONSUMED markers, and empties donated_modalities so the new
    per-modality flow starts from a clean slate.
    """
    AvailableText = apps.get_model("donations", "AvailableText")
    AvailableText.objects.all().update(
        status="available",
        reserved_by=None,
        reserved_at=None,
        reservation_token=None,
        reservation_modality=None,
        donated_modalities=[],
    )


class Migration(migrations.Migration):
    dependencies = [
        ("donations", "0010_availabletext_reservation_token_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="availabletext",
            name="reservation_modality",
            field=models.CharField(
                blank=True,
                choices=[("audio", "Audio"), ("handwritten", "Handwritten")],
                db_comment="Which modality the current reservation belongs to",
                db_index=True,
                max_length=16,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="availabletext",
            name="donated_modalities",
            field=ArrayField(
                base_field=models.CharField(
                    choices=[("audio", "Audio"), ("handwritten", "Handwritten")],
                    max_length=16,
                ),
                blank=True,
                db_comment=(
                    "Modalities (audio/handwritten) for which this text has "
                    "already been donated. The text leaves the corresponding "
                    "pool but stays available for any modality not in this "
                    "list."
                ),
                default=list,
                size=None,
            ),
        ),
        migrations.AddIndex(
            model_name="availabletext",
            index=GinIndex(
                fields=["donated_modalities"],
                name="availtext_donated_gin",
            ),
        ),
        migrations.RunPython(_reset_test_lifecycle_state, migrations.RunPython.noop),
    ]
