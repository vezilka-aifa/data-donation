from django.core.management.base import BaseCommand

from donations.text_lifecycle import release_stale_text_reservations


class Command(BaseCommand):
    help = "Release stale reserved texts that exceeded the reservation TTL."

    def handle(self, *args, **options):
        released_count = release_stale_text_reservations()
        self.stdout.write(
            self.style.SUCCESS(f"Released {released_count} stale text reservation(s).")
        )
