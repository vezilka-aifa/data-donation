"""Backfill AudioSubmission.audio_duration for legacy rows.

`audio_duration` was never written before duration was wired server-side, so
every pre-existing row is NULL - which zeroed the admin "total hours donated"
metric and blanked the /profile duration field. Probe each stored file and
stamp the duration.

Best-effort and idempotent: only NULL rows are touched, missing/unreadable
files are skipped (stay NULL), and the op is reversible to a no-op. Run as
non-atomic so a large table backfills in committed batches without holding one
long transaction/lock; a partial run is safely resumable by re-applying.
"""

from django.db import migrations

BATCH_SIZE = 200


def backfill_audio_duration(apps, schema_editor):
    AudioSubmission = apps.get_model("donations", "AudioSubmission")
    try:
        from donations.audio_duration import compute_audio_duration_seconds
    except ImportError:
        # Helper removed in a future refactor/squash. A fresh DB has no rows
        # to backfill, so degrade to a no-op rather than breaking `migrate`.
        return

    pending = []
    rows = AudioSubmission.objects.filter(audio_duration__isnull=True).only(
        "id", "audio_file", "audio_duration"
    )
    for submission in rows:
        audio_file = submission.audio_file
        if not audio_file:
            continue
        try:
            path = audio_file.path
        except (NotImplementedError, ValueError, OSError):
            continue
        duration = compute_audio_duration_seconds(path)
        if duration is None:
            continue
        submission.audio_duration = duration
        pending.append(submission)
        if len(pending) >= BATCH_SIZE:
            AudioSubmission.objects.bulk_update(pending, ["audio_duration"])
            pending.clear()
    if pending:
        AudioSubmission.objects.bulk_update(pending, ["audio_duration"])


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("donations", "0023_rawtextdonationfile_content_hash"),
    ]

    operations = [
        migrations.RunPython(
            backfill_audio_duration,
            migrations.RunPython.noop,
        ),
    ]
