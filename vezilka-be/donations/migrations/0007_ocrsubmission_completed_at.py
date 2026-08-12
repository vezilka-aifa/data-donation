from django.db import migrations, models


def backfill_completed_at(apps, schema_editor):
    OCRSubmission = apps.get_model("donations", "OCRSubmission")
    OCRSubmission.objects.filter(
        status="completed",
        completed_at__isnull=True,
    ).update(completed_at=models.F("updated_at"))


class Migration(migrations.Migration):
    dependencies = [
        ("donations", "0006_handwrittensubmissionimage"),
    ]

    operations = [
        migrations.AddField(
            model_name="ocrsubmission",
            name="completed_at",
            field=models.DateTimeField(
                blank=True,
                db_comment="Set when final searchable PDF generation is completed",
                db_index=True,
                null=True,
            ),
        ),
        migrations.RunPython(backfill_completed_at, migrations.RunPython.noop),
    ]
