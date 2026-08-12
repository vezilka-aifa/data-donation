"""Invert the NSFW review question: `not_nsfw` (preferred yes) becomes
`contains_nsfw` (preferred no).

The question's meaning flips, so existing data must move with it:
- DonationReview.answers: rename the key AND flip the boolean - a reviewer who
  said "yes, it's free of offensive content" (not_nsfw=True) now reads as "no, it
  doesn't contain offensive content" (contains_nsfw=False). Same judgement.
- Per-unit review_answer_tallies (AudioSubmission / HandwrittenSubmission /
  RawTextDonationFile): rename the key only, value unchanged. The tally counts
  *preferred* answers, and (flip answer + invert preferred) leaves that count
  invariant - so decisions, statuses, and points all stay correct, and the
  `tally == recompute-over-answers` invariant holds. (RawTextDonation no longer
  carries tallies - they moved per-file in 0030.)

Fully reversible: the operation is its own inverse (rename back + flip back).
Touches existing rows - pg_dump the affected tables before applying in prod
(see the deploy notes). apps.get_model only, per the data-migration rule.
"""

from django.db import migrations

OLD_KEY = "not_nsfw"
NEW_KEY = "contains_nsfw"


def _rename_in_dict(d, old, new, *, flip):
    """Rename `old`->`new` in dict `d` iff `old` is present. Returns True if the
    dict changed. With flip=True the boolean value is negated (for answers);
    with flip=False the value carries over unchanged (for tallies)."""
    if not isinstance(d, dict) or old not in d:
        return False
    value = d.pop(old)
    d[new] = (not value) if flip else value
    return True


def _migrate(apps, *, old, new):
    DonationReview = apps.get_model("donations", "DonationReview")
    # answers: rename + flip the boolean.
    for review in DonationReview.objects.iterator():
        if _rename_in_dict(review.answers, old, new, flip=True):
            review.save(update_fields=["answers"])

    # tallies: rename only (count of preferred answers is invariant).
    for model_name in ("AudioSubmission", "HandwrittenSubmission", "RawTextDonationFile"):
        Model = apps.get_model("donations", model_name)
        for unit in Model.objects.iterator():
            if _rename_in_dict(unit.review_answer_tallies, old, new, flip=False):
                unit.save(update_fields=["review_answer_tallies"])


def forward(apps, schema_editor):
    _migrate(apps, old=OLD_KEY, new=NEW_KEY)


def reverse(apps, schema_editor):
    _migrate(apps, old=NEW_KEY, new=OLD_KEY)


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0031_backfill_raw_text_file_status"),
    ]

    operations = [
        migrations.RunPython(forward, reverse),
    ]
