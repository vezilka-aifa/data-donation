"""Community review: replace the single accept/reject vote + approval counter
with per-question preferred-answer tallies.

- Drops DonationReview.approved (the decision is now derived from `answers`).
- Drops review_approve_count and adds review_answer_tallies (JSON) on the three
  donation models.
- Resets any in-flight PENDING donation's review state: their old reviews were
  scored under the vote scheme and their (empty) new tallies could never reach
  the per-category threshold, so we clear them and let review restart cleanly.

DESTRUCTIVE (drops the NOT NULL `approved` column). pg_dump the affected tables
to ~/backups/ before applying in any environment with data worth keeping.
"""

from django.db import migrations, models


def reset_pending_reviews(apps, schema_editor):
    DonationReview = apps.get_model("donations", "DonationReview")
    specs = [
        ("audio", "AudioSubmission"),
        ("handwritten", "HandwrittenSubmission"),
        ("raw_text", "RawTextDonation"),
    ]
    for donation_type, model_name in specs:
        Model = apps.get_model("donations", model_name)
        pending_ids = list(
            Model.objects.filter(status="pending", review_count__gt=0).values_list(
                "id", flat=True
            )
        )
        if not pending_ids:
            continue
        DonationReview.objects.filter(
            donation_type=donation_type, donation_id__in=pending_ids
        ).delete()
        Model.objects.filter(id__in=pending_ids).update(
            review_count=0, review_answer_tallies={}
        )


_TALLY_FIELD = dict(
    default=dict,
    blank=True,
    db_comment=(
        "Per-question preferred-answer counts {question_id: count}. The review "
        "decision is derived from these (≥7 of 10 per category ⇒ accepted; a "
        "category that can't reach 7 ⇒ rejected)."
    ),
)


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0027_audiosubmission_owner_ip_hash_and_more"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="audiosubmission", name="review_approve_count"
        ),
        migrations.RemoveField(
            model_name="handwrittensubmission", name="review_approve_count"
        ),
        migrations.RemoveField(
            model_name="rawtextdonation", name="review_approve_count"
        ),
        migrations.AddField(
            model_name="audiosubmission",
            name="review_answer_tallies",
            field=models.JSONField(**_TALLY_FIELD),
        ),
        migrations.AddField(
            model_name="handwrittensubmission",
            name="review_answer_tallies",
            field=models.JSONField(**_TALLY_FIELD),
        ),
        migrations.AddField(
            model_name="rawtextdonation",
            name="review_answer_tallies",
            field=models.JSONField(**_TALLY_FIELD),
        ),
        migrations.RemoveField(model_name="donationreview", name="approved"),
        migrations.RunPython(reset_pending_reviews, migrations.RunPython.noop),
    ]
