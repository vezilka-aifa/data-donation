"""Print a quick summary of recent audit activity.

    python manage.py audit_stats --since 7d

Designed for ops eyeballing - for richer dashboards query the
`audit_auditevent` table directly or via the Django admin filters.
"""

import re
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count, Q
from django.utils import timezone

from audit.models import AuditEvent


_SINCE_PATTERN = re.compile(r"^(?P<n>\d+)(?P<unit>[smhdw])$", re.IGNORECASE)
_UNIT_TO_SECONDS = {
    "s": 1,
    "m": 60,
    "h": 60 * 60,
    "d": 60 * 60 * 24,
    "w": 60 * 60 * 24 * 7,
}


def _parse_since(value: str) -> timedelta:
    m = _SINCE_PATTERN.match(value.strip())
    if not m:
        raise CommandError(
            f"--since must be like '7d', '24h', '30m'; got {value!r}."
        )
    seconds = int(m.group("n")) * _UNIT_TO_SECONDS[m.group("unit").lower()]
    return timedelta(seconds=seconds)


class Command(BaseCommand):
    help = "Summarise recent audit events: counts per action, top actors, error rate."

    def add_arguments(self, parser):
        parser.add_argument(
            "--since",
            default="7d",
            help="Time window - e.g. 24h, 7d, 30d. Default: 7d.",
        )
        parser.add_argument(
            "--top",
            type=int,
            default=10,
            help="How many top actors to show. Default: 10.",
        )

    def handle(self, *args, **options):
        window = _parse_since(options["since"])
        cutoff = timezone.now() - window
        qs = AuditEvent.objects.filter(created_at__gte=cutoff)

        total = qs.count()
        successes = qs.filter(success=True).count()
        failures = total - successes
        error_rate = (failures / total * 100) if total else 0.0

        self.stdout.write(f"Window:       last {options['since']} (since {cutoff:%Y-%m-%d %H:%M:%S})")
        self.stdout.write(f"Events:       {total}")
        self.stdout.write(f"Successes:    {successes}")
        self.stdout.write(f"Failures:     {failures}  ({error_rate:.1f}% error rate)")

        if total == 0:
            return

        self.stdout.write("")
        self.stdout.write("By category:")
        for row in (
            qs.values("category")
            .annotate(n=Count("id"))
            .order_by("-n")
        ):
            self.stdout.write(f"  {row['category']:<12} {row['n']}")

        self.stdout.write("")
        self.stdout.write("By action (top 20):")
        for row in (
            qs.values("action")
            .annotate(n=Count("id"), failed=Count("id", filter=Q(success=False)))
            .order_by("-n")[:20]
        ):
            failed_marker = f"  ({row['failed']} failed)" if row["failed"] else ""
            self.stdout.write(f"  {row['action']:<40} {row['n']}{failed_marker}")

        self.stdout.write("")
        self.stdout.write(f"Top {options['top']} actors:")
        for row in (
            qs.exclude(actor__isnull=True)
            .values("actor_email_snapshot")
            .annotate(n=Count("id"))
            .order_by("-n")[: options["top"]]
        ):
            self.stdout.write(
                f"  {row['actor_email_snapshot'] or '<anon>':<40} {row['n']}"
            )
