from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("authorization", "0009_user_terms_accepted_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="scanned_text_points",
            field=models.PositiveIntegerField(db_index=True, default=0),
        ),
    ]
