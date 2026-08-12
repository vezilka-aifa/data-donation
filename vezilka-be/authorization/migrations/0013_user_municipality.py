from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("authorization", "0012_user_avatar"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="municipality",
            field=models.CharField(blank=True, default="", max_length=128),
        ),
    ]
