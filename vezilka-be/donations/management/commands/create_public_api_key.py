"""Issue a public-donation API key for a crawler or agent.

    docker compose exec backend python manage.py create_public_api_key \
        --label "coworker-A crawler"

    # shared key for a known group, chosen rather than generated:
    docker compose exec backend python manage.py create_public_api_key \
        --label "lab11-student-agents" --key 'Laboratorija11!'

Prints the raw key exactly ONCE (only its SHA-256 is stored). The caller sends it
on the `X-Donation-Api-Key` header. Revoke later by unticking `is_active` in the
admin (donations → Public API keys) — note that revoking a *shared* key cuts off
every holder at once, which is why per-holder keys are the default.
"""

from django.core.management.base import BaseCommand, CommandError

from donations.models import PublicApiKey


class Command(BaseCommand):
    help = "Issue a public-donation API key for a crawler (prints the raw key once)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--label",
            required=True,
            help="Human name for the crawler this key belongs to (must be unique).",
        )
        parser.add_argument(
            "--key",
            default=None,
            help=(
                "Use this exact raw key instead of generating one. For a shared key "
                "handed to a known group; a generated key is stronger and a "
                "per-holder key can be revoked without cutting off everyone else."
            ),
        )

    def handle(self, *args, **options):
        label = (options["label"] or "").strip()
        if not label:
            raise CommandError("--label must be non-empty.")
        if PublicApiKey.objects.filter(label=label).exists():
            raise CommandError(f"A key labelled {label!r} already exists.")

        chosen_key = (options.get("key") or "").strip() or None
        if chosen_key and PublicApiKey.objects.filter(
            key_hash=PublicApiKey.hash_key(chosen_key)
        ).exists():
            raise CommandError("That key is already in use by another row.")

        row, raw_key = PublicApiKey.issue(label=label, raw_key=chosen_key)

        self.stdout.write(
            self.style.SUCCESS(f"Issued API key for {label!r} (id={row.id}).")
        )
        self.stdout.write(f"  prefix: {row.key_prefix}")
        self.stdout.write(
            self.style.WARNING("  raw key (shown ONCE — store it now):")
        )
        self.stdout.write(f"  {raw_key}")
        self.stdout.write("")
        self.stdout.write(
            "The crawler sends this on the 'X-Donation-Api-Key' request header."
        )
