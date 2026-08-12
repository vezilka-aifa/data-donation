from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("authorization", "0006_remove_user_welcome_email_sent_at"),
    ]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="email",
            field=models.EmailField(blank=True, max_length=254, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="user",
            name="email_setup_completed_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
    ]
