from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("authorization", "0003_user_audio_points_user_handwritten_points_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="email_confirmed_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
    ]
