from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("authorization", "0008_socialaccount"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="terms_accepted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
