from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0011_availabletext_modality_tracking"),
    ]

    operations = [
        migrations.AddField(
            model_name="ocrsubmission",
            name="owner_token",
            field=models.CharField(
                blank=True,
                db_comment=(
                    "Anonymous ownership token (secrets.token_hex(32)). Minted at "
                    "create-time when owner is null and required as the "
                    "X-OCR-Submission-Token header on every subsequent call. Never "
                    "logged or echoed in responses beyond the initial header."
                ),
                max_length=64,
                null=True,
            ),
        ),
    ]
