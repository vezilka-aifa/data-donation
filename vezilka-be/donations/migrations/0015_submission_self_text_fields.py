from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0014_dialect_field_on_availabletext"),
    ]

    operations = [
        # AudioSubmission gains the system/user toggle handwriting already has.
        migrations.AddField(
            model_name="audiosubmission",
            name="type_of_text",
            field=models.CharField(
                choices=[("system", "System"), ("user", "User")],
                db_comment=(
                    "Reuses the HandwrittenTextOrigin enum (system|user) "
                    "since the values are modality-neutral. Class rename "
                    "to SourceTextOrigin is deferred to a later cleanup."
                ),
                default="system",
                max_length=16,
            ),
        ),
        # Donor-asserted dialect - independent from AvailableText.dialect.
        migrations.AddField(
            model_name="audiosubmission",
            name="dialect",
            field=models.CharField(
                blank=True,
                choices=[("unknown", "Непознат")],
                db_comment=(
                    "Donor-asserted dialect at submit time. Independent "
                    "from AvailableText.dialect; captures the donor's "
                    "actual spoken style which may differ from the "
                    "source text's regional dialect."
                ),
                db_index=True,
                max_length=24,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="handwrittensubmission",
            name="dialect",
            field=models.CharField(
                blank=True,
                choices=[("unknown", "Непознат")],
                db_comment=(
                    "Donor-asserted dialect at submit time. Independent "
                    "from AvailableText.dialect; useful for capturing the "
                    "donor's actual reading/writing style which may differ "
                    "from the source text's regional dialect."
                ),
                db_index=True,
                max_length=24,
                null=True,
            ),
        ),
        # Hybrid is_digital - donor asserts, server verifies.
        migrations.AddField(
            model_name="audiosubmission",
            name="is_digital",
            field=models.BooleanField(
                blank=True,
                db_comment=(
                    "Whether the uploaded source_text_file has a text "
                    "layer (searchable PDF) vs needs OCR. Donor-asserted "
                    "in the submit overlay; server probes the file and "
                    "overrides if wrong. Null when no source_text_file."
                ),
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="handwrittensubmission",
            name="is_digital",
            field=models.BooleanField(
                blank=True,
                db_comment=(
                    "Whether the uploaded source_text_file has a text "
                    "layer (searchable PDF) vs needs OCR (image / scanned "
                    "PDF). Donor-asserted in the submit overlay; server "
                    "probes the file and overrides if wrong. Null when "
                    "no source_text_file."
                ),
                null=True,
            ),
        ),
        # Optional source-text upload for self-text mode.
        migrations.AddField(
            model_name="audiosubmission",
            name="source_text_file",
            field=models.FileField(
                blank=True,
                db_comment=(
                    "Optional PDF/PNG/JPG of the source text the donor "
                    "uploaded in self-text mode. Null when the donor "
                    "typed the text or is donating against a system text."
                ),
                null=True,
                upload_to="submission_sources/audio/%Y/%m/%d/",
            ),
        ),
        migrations.AddField(
            model_name="handwrittensubmission",
            name="source_text_file",
            field=models.FileField(
                blank=True,
                db_comment=(
                    "Optional PDF/PNG/JPG of the source text the donor "
                    "uploaded in self-text mode. Null when the donor "
                    "typed the text or is donating against a system text."
                ),
                null=True,
                upload_to="submission_sources/handwritten/%Y/%m/%d/",
            ),
        ),
    ]
