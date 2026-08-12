import os

from django.core.management.base import BaseCommand, CommandError

from authorization.models import User


class Command(BaseCommand):
    help = (
        "Create a superuser non-interactively from environment variables. "
        "Requires SEED_SUPERUSER_EMAIL and SEED_SUPERUSER_PASSWORD; "
        "SEED_SUPERUSER_USERNAME, SEED_SUPERUSER_FIRST_NAME and "
        "SEED_SUPERUSER_LAST_NAME are optional. Intended for automated "
        "provisioning - use `createsuperuser` interactively otherwise. "
        "No credentials are hardcoded and there are no defaults."
    )

    def handle(self, *args, **options):
        email = os.environ.get("SEED_SUPERUSER_EMAIL", "").strip()
        password = os.environ.get("SEED_SUPERUSER_PASSWORD", "")

        if not email or not password:
            raise CommandError(
                "SEED_SUPERUSER_EMAIL and SEED_SUPERUSER_PASSWORD must both be "
                "set. Refusing to create a superuser with default credentials."
            )

        username = os.environ.get("SEED_SUPERUSER_USERNAME", "").strip() or email.split("@")[0]
        first_name = os.environ.get("SEED_SUPERUSER_FIRST_NAME", "").strip()
        last_name = os.environ.get("SEED_SUPERUSER_LAST_NAME", "").strip()

        if User.objects.filter(email=email).exists():
            self.stdout.write(
                self.style.WARNING(f"User with email {email} already exists. Skipping.")
            )
            return

        User.objects.create_superuser(
            email=email,
            username=username,
            first_name=first_name,
            last_name=last_name,
            password=password,
        )
        self.stdout.write(self.style.SUCCESS(f"Superuser created: {email}"))
