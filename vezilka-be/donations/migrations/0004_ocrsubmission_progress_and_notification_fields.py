from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("donations", "0003_alter_ocrsubmission_status"),
    ]

    operations = [
        migrations.AddField(
            model_name="ocrsubmission",
            name="completion_email_sent_at",
            field=models.DateTimeField(
                blank=True,
                db_comment="Set when the final OCR completion email has been sent",
                db_index=True,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="ocrsubmission",
            name="completed_batch_count",
            field=models.PositiveIntegerField(db_index=True, default=0),
        ),
        migrations.AddField(
            model_name="ocrsubmission",
            name="notification_email",
            field=models.EmailField(
                blank=True,
                db_comment="Optional email to notify when full OCR processing finishes",
                max_length=254,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="ocrsubmission",
            name="processed_page_count",
            field=models.PositiveIntegerField(db_index=True, default=0),
        ),
        migrations.AddField(
            model_name="ocrsubmission",
            name="total_batch_count",
            field=models.PositiveIntegerField(db_index=True, default=1),
        ),
    ]
