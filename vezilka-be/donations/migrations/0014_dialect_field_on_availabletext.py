from django.db import migrations, models


def _drain_reservations(apps, _schema_editor):
    """Belt-and-braces - multi-donate makes reservations unused, but any
    rows still sitting in RESERVED with stale ownership would block user
    deletes (reserved_by is on_delete=PROTECT). Clear the lot."""
    AvailableText = apps.get_model("donations", "AvailableText")
    AvailableText.objects.filter(status="reserved").update(
        status="available",
        reserved_by=None,
        reserved_at=None,
        reservation_token=None,
        reservation_modality=None,
    )


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0013_backfill_5x_leaderboard_points"),
    ]

    operations = [
        migrations.AddField(
            model_name="availabletext",
            name="dialect",
            field=models.CharField(
                blank=True,
                choices=[("unknown", "Непознат")],
                db_comment=(
                    "Curated dialect of this source text; null for "
                    "legacy / unlabelled rows. Donor-asserted dialect "
                    "lives on the Submission model and can differ from "
                    "this curated value."
                ),
                db_index=True,
                max_length=24,
                null=True,
            ),
        ),
        migrations.RunPython(_drain_reservations, migrations.RunPython.noop),
    ]
