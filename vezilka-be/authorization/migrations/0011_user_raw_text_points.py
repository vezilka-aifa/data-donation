from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("authorization", "0010_user_scanned_text_points"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="raw_text_points",
            field=models.PositiveIntegerField(db_index=True, default=0),
        ),
    ]
