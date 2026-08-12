from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("donations", "0021_rawtextdonationfile_page_count"),
    ]

    operations = [
        migrations.AddField(
            model_name="availabletext",
            name="source_book",
            field=models.CharField(
                blank=True,
                db_comment=(
                    "Book/work this text is an excerpt of; shown to donors as "
                    "attribution. Null for standalone / unattributed texts."
                ),
                max_length=255,
                null=True,
            ),
        ),
    ]
