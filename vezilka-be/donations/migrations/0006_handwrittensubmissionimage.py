from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("donations", "0005_alter_ocrsubmission_status"),
    ]

    operations = [
        migrations.CreateModel(
            name="HandwrittenSubmissionImage",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "image_file",
                    models.ImageField(upload_to="handwritten_submissions/%Y/%m/%d/"),
                ),
                ("position", models.PositiveIntegerField(db_index=True, default=0)),
                (
                    "submission",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="images",
                        to="donations.handwrittensubmission",
                    ),
                ),
            ],
            options={
                "ordering": ("position", "id"),
            },
        ),
        migrations.AddConstraint(
            model_name="handwrittensubmissionimage",
            constraint=models.UniqueConstraint(
                fields=("submission", "position"),
                name="unique_handwritten_submission_image_position",
            ),
        ),
    ]
