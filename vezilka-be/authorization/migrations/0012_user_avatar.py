from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("authorization", "0011_user_raw_text_points"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="avatar",
            field=models.ImageField(
                blank=True,
                null=True,
                upload_to="avatars/",
                db_comment="Public profile avatar (normalized 256x256 JPEG).",
            ),
        ),
    ]
