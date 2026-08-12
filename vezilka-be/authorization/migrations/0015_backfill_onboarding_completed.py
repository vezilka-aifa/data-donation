from django.db import migrations
from django.utils import timezone


def backfill_onboarding_completed(apps, schema_editor):
    """Mark every EXISTING user as already onboarded so the new one-shot
    /complete-signup onboarding only ever prompts accounts created from here
    on. New rows default to NULL → they get prompted at first login."""
    User = apps.get_model("authorization", "User")
    User.objects.filter(onboarding_completed_at__isnull=True).update(
        onboarding_completed_at=timezone.now()
    )


def reverse_noop(apps, schema_editor):
    # Irreversible in practice - we can't distinguish backfilled rows from
    # genuinely-onboarded ones. No-op on reverse.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("authorization", "0014_user_onboarding_completed_at"),
    ]

    operations = [
        migrations.RunPython(backfill_onboarding_completed, reverse_noop),
    ]
