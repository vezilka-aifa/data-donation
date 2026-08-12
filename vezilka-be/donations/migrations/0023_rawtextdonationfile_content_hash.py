import hashlib

from django.db import migrations, models


def backfill_content_hashes(apps, schema_editor):
    """Best-effort: hash already-stored raw-text files so prior donations
    also block future 1:1 re-uploads. Files whose bytes are missing /
    unreadable are left NULL and simply won't participate in dedup.
    """
    RawTextDonationFile = apps.get_model("donations", "RawTextDonationFile")
    for f in RawTextDonationFile.objects.filter(content_hash__isnull=True).iterator():
        try:
            f.file.open("rb")
            h = hashlib.sha256()
            for chunk in f.file.chunks():
                h.update(chunk)
            f.content_hash = h.hexdigest()
            f.save(update_fields=["content_hash"])
        except Exception:
            pass
        finally:
            try:
                f.file.close()
            except Exception:
                pass


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0022_availabletext_source_book"),
    ]

    operations = [
        migrations.AddField(
            model_name="rawtextdonationfile",
            name="content_hash",
            field=models.CharField(
                blank=True,
                db_comment=(
                    "SHA-256 hex of the file bytes; used to reject 1:1 duplicate "
                    "donations. Null for legacy rows / files whose bytes could not "
                    "be re-read during backfill."
                ),
                db_index=True,
                max_length=64,
                null=True,
            ),
        ),
        migrations.RunPython(backfill_content_hashes, migrations.RunPython.noop),
    ]
