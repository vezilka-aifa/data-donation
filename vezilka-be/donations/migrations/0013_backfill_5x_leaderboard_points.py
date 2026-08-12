"""Backfill handwritten + audio leaderboard points to the new 5x weighting.

Until now `compute_handwritten_points` / `compute_audio_points` awarded 1
point per word; the FE display has always been 5 points per word. Aligning
the BE to the FE means every previously-accepted submission needs its
`awarded_points` recomputed under the new formula, and the cached per-user
aggregates on the User model need to be re-summed.

OCR submissions are unaffected - they keep their `ceil(words * 0.01)`
formula.
"""

from django.db import migrations
from django.db.models import Sum


HANDWRITTEN_POINTS_PER_WORD_NEW = 5
AUDIO_POINTS_PER_WORD_NEW = 5
HANDWRITTEN_POINTS_PER_WORD_OLD = 1
AUDIO_POINTS_PER_WORD_OLD = 1


def _word_count(text):
    if not isinstance(text, str):
        return 0
    stripped = text.strip()
    return len(stripped.split()) if stripped else 0


def _rebackfill(apps, *, hw_per_word, audio_per_word):
    HandwrittenSubmission = apps.get_model("donations", "HandwrittenSubmission")
    AudioSubmission = apps.get_model("donations", "AudioSubmission")
    OCRSubmission = apps.get_model("donations", "OCRSubmission")
    User = apps.get_model("authorization", "User")

    affected_owner_ids = set()

    for sub in HandwrittenSubmission.objects.filter(
        owner_id__isnull=False, status="accepted"
    ).iterator():
        new_points = _word_count(sub.digital_text) * hw_per_word
        if sub.awarded_points != new_points:
            sub.awarded_points = new_points
            sub.save(update_fields=["awarded_points"])
            affected_owner_ids.add(sub.owner_id)

    for sub in AudioSubmission.objects.filter(
        owner_id__isnull=False, status="accepted"
    ).iterator():
        new_points = _word_count(sub.digital_text) * audio_per_word
        if sub.awarded_points != new_points:
            sub.awarded_points = new_points
            sub.save(update_fields=["awarded_points"])
            affected_owner_ids.add(sub.owner_id)

    for owner_id in affected_owner_ids:
        hw = (
            HandwrittenSubmission.objects.filter(owner_id=owner_id).aggregate(
                t=Sum("awarded_points")
            )["t"]
            or 0
        )
        aud = (
            AudioSubmission.objects.filter(owner_id=owner_id).aggregate(
                t=Sum("awarded_points")
            )["t"]
            or 0
        )
        ocr = (
            OCRSubmission.objects.filter(owner_id=owner_id).aggregate(
                t=Sum("awarded_points")
            )["t"]
            or 0
        )
        total = hw + aud + ocr
        User.objects.filter(pk=owner_id).update(
            handwritten_points=hw,
            audio_points=aud,
            ocr_points=ocr,
            total_points=total,
            leaderboard_points=float(total),
        )


def forwards(apps, schema_editor):
    _rebackfill(
        apps,
        hw_per_word=HANDWRITTEN_POINTS_PER_WORD_NEW,
        audio_per_word=AUDIO_POINTS_PER_WORD_NEW,
    )


def backwards(apps, schema_editor):
    _rebackfill(
        apps,
        hw_per_word=HANDWRITTEN_POINTS_PER_WORD_OLD,
        audio_per_word=AUDIO_POINTS_PER_WORD_OLD,
    )


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0012_ocrsubmission_owner_token"),
    ]

    operations = [
        migrations.RunPython(forwards, reverse_code=backwards),
    ]
