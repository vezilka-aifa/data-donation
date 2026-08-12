"""Backfill points for already-submitted audio / handwritten / raw-text rows.

Points are now credited at submission time and revoked only if an admin rejects
(see leaderboard_points.compute_* - they now score everything except REJECTED).
Rows submitted before this change still have awarded_points=0 while PENDING, so
re-sync every non-rejected, owner-bearing submission. Each sync sets the row's
awarded_points and recalculates that owner's totals, so user point fields
self-correct.

Best-effort and idempotent: re-applying is safe; anonymous rows score 0; OCR and
scanned-text are untouched (they already credit on the user's own finalize/submit).
Run non-atomic so a large table backfills in committed steps; a partial run is
safely resumable by re-applying.
"""

from django.db import migrations


def backfill_instant_points(apps, schema_editor):
    try:
        from donations.choices import SubmissionStatus
        from donations.leaderboard_points import (
            sync_audio_submission_points,
            sync_handwritten_submission_points,
            sync_raw_text_donation_points,
        )
    except ImportError:
        # Helpers gone in a future refactor/squash; a fresh DB has no rows to
        # backfill, so degrade to a no-op rather than breaking migrate.
        return

    # Use HISTORICAL models so the SELECT only references columns that exist at
    # this migration's point in history - fields added by LATER migrations
    # (e.g. owner_ip_hash / review_count in 0027) would otherwise make a
    # from-scratch `migrate` (CI, fresh deploy) fail with "column does not
    # exist". The sync_* helpers below only run when rows exist (legacy DBs at
    # their current schema); a fresh DB has none, so they're never reached.
    AudioSubmission = apps.get_model("donations", "AudioSubmission")
    HandwrittenSubmission = apps.get_model("donations", "HandwrittenSubmission")
    RawTextDonation = apps.get_model("donations", "RawTextDonation")

    pairs = (
        (AudioSubmission, sync_audio_submission_points),
        (HandwrittenSubmission, sync_handwritten_submission_points),
        (RawTextDonation, sync_raw_text_donation_points),
    )
    for model, sync in pairs:
        # Materialize (no .iterator()) so the per-row save/recalc writes don't
        # collide with an open server-side cursor on the same connection.
        rows = list(
            model.objects.filter(owner_id__isnull=False).exclude(
                status=SubmissionStatus.REJECTED
            )
        )
        for submission in rows:
            sync(submission)


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("donations", "0024_backfill_audio_duration"),
    ]

    operations = [
        migrations.RunPython(
            backfill_instant_points,
            migrations.RunPython.noop,
        ),
    ]
