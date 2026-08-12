from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("authorization", "0005_grandfather_email_confirmed_at"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="user",
            name="welcome_email_sent_at",
        ),
    ]
