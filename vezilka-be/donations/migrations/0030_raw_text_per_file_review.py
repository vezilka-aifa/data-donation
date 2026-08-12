"""Raw-text community review becomes PER-DOCUMENT.

Each RawTextDonationFile gets its own review state (status / review_count /
review_answer_tallies); DonationReview gains a nullable reviewed_file pointing at
the reviewed document (NULL for audio/handwritten); the unique constraint is
re-keyed to the review unit with nulls_distinct=False so audio/handwritten still
dedupe per donation. The donation-level review counters move to the files.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0029_alter_donationreview_answers"),
    ]

    operations = [
        migrations.AddField(
            model_name="rawtextdonationfile",
            name="status",
            field=models.CharField(
                choices=[
                    ("accepted", "Accepted"),
                    ("rejected", "Rejected"),
                    ("pending", "Pending"),
                ],
                db_comment=(
                    "Per-document community-review status. The parent donation's "
                    "status is a rollup of its files (all accepted ⇒ accepted, all "
                    "rejected ⇒ rejected, else pending)."
                ),
                db_index=True,
                default="pending",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="rawtextdonationfile",
            name="review_count",
            field=models.PositiveIntegerField(
                db_comment="Community reviews received for THIS document (capped at 10).",
                db_index=True,
                default=0,
            ),
        ),
        migrations.AddField(
            model_name="rawtextdonationfile",
            name="review_answer_tallies",
            field=models.JSONField(
                blank=True,
                db_comment=(
                    "Per-question preferred-answer counts {question_id: count} for "
                    "THIS document. Decision derived from these (≥7 of 10 per "
                    "category ⇒ accepted; a category that can't reach 7 ⇒ rejected)."
                ),
                default=dict,
            ),
        ),
        migrations.AddField(
            model_name="donationreview",
            name="reviewed_file",
            field=models.ForeignKey(
                blank=True,
                db_comment=(
                    "The reviewed document for raw_text reviews (the per-file "
                    "review unit). NULL for audio/handwritten, whose unit is the "
                    "whole submission."
                ),
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="reviews",
                to="donations.rawtextdonationfile",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="donationreview",
            name="uniq_review_per_user_per_donation",
        ),
        migrations.AddConstraint(
            model_name="donationreview",
            constraint=models.UniqueConstraint(
                fields=("donation_type", "donation_id", "reviewed_file", "reviewer"),
                name="uniq_review_per_user_per_unit",
                nulls_distinct=False,
            ),
        ),
        migrations.AddIndex(
            model_name="donationreview",
            index=models.Index(
                fields=["donation_type", "reviewed_file"],
                name="review_reviewed_file_idx",
            ),
        ),
        migrations.RemoveField(
            model_name="rawtextdonation",
            name="review_count",
        ),
        migrations.RemoveField(
            model_name="rawtextdonation",
            name="review_answer_tallies",
        ),
    ]
