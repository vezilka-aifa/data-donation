from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0028_review_per_question_tally"),
    ]

    operations = [
        migrations.AlterField(
            model_name="donationreview",
            name="answers",
            field=models.JSONField(
                blank=True,
                db_comment="Yes/no questionnaire answers keyed by question id. Authoritative - the donation decision is derived from these (see review_questions.py).",
                default=dict,
            ),
        ),
    ]
