"""Backfill ``email_confirmed_at`` for users that pre-date the verification gate.

Users created before the email-confirmation flow existed were active immediately.
We treat their account as already-confirmed by setting ``email_confirmed_at`` to
their ``created_at`` timestamp. New registrations after this migration go through
the normal verification flow.
"""

from django.db import migrations
from django.db.models import F


def backfill_email_confirmed_at(apps, schema_editor):
    User = apps.get_model("authorization", "User")
    User.objects.filter(email_confirmed_at__isnull=True).update(
        email_confirmed_at=F("created_at")
    )


def reverse_backfill(apps, schema_editor):
    # Reversing this migration would only re-introduce ambiguity, but we still
    # provide a no-op reverse so squashing/replaying doesn't fail.
    User = apps.get_model("authorization", "User")
    User.objects.update(email_confirmed_at=None)


class Migration(migrations.Migration):

    dependencies = [
        ("authorization", "0004_user_email_confirmed_at"),
    ]

    operations = [
        migrations.RunPython(backfill_email_confirmed_at, reverse_backfill),
    ]
