"""Print the audit timeline for a single user.

    python manage.py audit_user_activity --user alice@example.com
    python manage.py audit_user_activity --user alice@example.com --limit 100
    python manage.py audit_user_activity --user alice@example.com --since 30d
"""

import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from audit.models import AuditEvent

User = get_user_model()


_SINCE_PATTERN = re.compile(r"^(?P<n>\d+)(?P<unit>[smhdw])$", re.IGNORECASE)
_UNIT_TO_SECONDS = {"s": 1, "m": 60, "h": 60 * 60, "d": 86400, "w": 604800}


def _parse_since(value: str | None) -> timedelta | None:
    if not value:
        return None
    m = _SINCE_PATTERN.match(value.strip())
    if not m:
        raise CommandError(
            f"--since must be like '24h', '7d', '30d'; got {value!r}."
        )
    return timedelta(
        seconds=int(m.group("n")) * _UNIT_TO_SECONDS[m.group("unit").lower()]
    )


class Command(BaseCommand):
    help = (
        "Print the audit timeline for a single user (by email). "
        "Matches on both the live FK and the frozen email snapshot, so "
        "events for already-deleted users still surface."
    )

    def add_arguments(self, parser):
        parser.add_argument("--user", required=True, help="User email (case-insensitive).")
        parser.add_argument("--since", help="Optional window like '24h', '7d', '30d'.")
        parser.add_argument(
            "--limit", type=int, default=50, help="Max events to display. Default: 50."
        )

    def handle(self, *args, **options):
        email = options["user"].strip().lower()
        if not email:
            raise CommandError("--user cannot be empty.")

        from django.db.models import Q

        user = User.objects.filter(email__iexact=email).first()
        if user is not None:
            # Match either by FK or by the frozen email snapshot - covers
            # users that were later deleted or whose email changed.
            qs = AuditEvent.objects.filter(
                Q(actor=user) | Q(actor_email_snapshot__iexact=email)
            )
        else:
            qs = AuditEvent.objects.filter(actor_email_snapshot__iexact=email)

        window = _parse_since(options.get("since"))
        if window is not None:
            qs = qs.filter(created_at__gte=timezone.now() - window)

        qs = qs.order_by("-created_at")[: options["limit"]]

        events = list(qs)
        if not events:
            self.stdout.write(
                f"No audit events found for {email}"
                + (f" in the last {options['since']}" if options.get('since') else "")
                + "."
            )
            return

        self.stdout.write(
            f"Timeline for {email} ({'live user' if user else 'deleted / unknown user'}); "
            f"{len(events)} event(s):"
        )
        self.stdout.write("")
        for ev in events:
            status_marker = "  " if ev.success else "✗ "
            target = f" → {ev.target_repr}" if ev.target_repr else ""
            ip = f" ip={ev.actor_ip}" if ev.actor_ip else ""
            self.stdout.write(
                f"{status_marker}{ev.created_at:%Y-%m-%d %H:%M:%S}  "
                f"{ev.category:<10} {ev.action}{target}{ip}"
            )
            if ev.error_message:
                self.stdout.write(f"      error: {ev.error_message}")
            if ev.metadata:
                self.stdout.write(f"      metadata: {ev.metadata}")
