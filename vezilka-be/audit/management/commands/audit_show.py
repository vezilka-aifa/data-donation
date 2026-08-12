"""Print full audit entries with flexible filters.

    python manage.py audit_show                          # latest 20
    python manage.py audit_show --limit 50
    python manage.py audit_show --since 24h
    python manage.py audit_show --action auth.user.login.failed
    python manage.py audit_show --category donation
    python manage.py audit_show --request-id 3698c1f3ce7444609a04fac222d37d52
    python manage.py audit_show --user alice@example.com --since 7d
    python manage.py audit_show --failures-only --since 1h
    python manage.py audit_show --id 1234

Designed for ops inspection in the terminal. For aggregate stats use
`audit_stats`; for a user-scoped timeline use `audit_user_activity`.
"""

import json
import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone

from audit.models import AuditEvent

User = get_user_model()


_SINCE_PATTERN = re.compile(r"^(?P<n>\d+)(?P<unit>[smhdw])$", re.IGNORECASE)
_UNIT_TO_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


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
        "Print full audit entries (all fields) matching the supplied filters. "
        "Defaults to the latest 20 events across the whole log."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--id",
            type=int,
            help="Lookup a single event by primary key. Overrides other filters.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=20,
            help="Max events to print. Default: 20.",
        )
        parser.add_argument("--since", help="Time window like '1h', '24h', '7d'.")
        parser.add_argument(
            "--action",
            help="Exact action match, e.g. 'auth.user.login.failed'.",
        )
        parser.add_argument(
            "--category",
            help="Exact category match, e.g. 'donation'.",
        )
        parser.add_argument(
            "--request-id",
            dest="request_id",
            help="All events for a single request id.",
        )
        parser.add_argument(
            "--user",
            help="Match actor by email (live FK or frozen snapshot).",
        )
        parser.add_argument(
            "--failures-only",
            action="store_true",
            help="Only show events with success=False.",
        )
        parser.add_argument(
            "--oldest-first",
            action="store_true",
            help="Sort ascending instead of newest-first.",
        )

    def handle(self, *args, **options):
        if options["id"]:
            try:
                event = AuditEvent.objects.get(pk=options["id"])
            except AuditEvent.DoesNotExist:
                raise CommandError(f"No AuditEvent with id={options['id']}.")
            self._print_event(event)
            return

        qs = AuditEvent.objects.all()
        window = _parse_since(options.get("since"))
        if window is not None:
            qs = qs.filter(created_at__gte=timezone.now() - window)
        if options.get("action"):
            qs = qs.filter(action=options["action"])
        if options.get("category"):
            qs = qs.filter(category=options["category"])
        if options.get("request_id"):
            qs = qs.filter(request_id=options["request_id"])
        if options.get("failures_only"):
            qs = qs.filter(success=False)
        if options.get("user"):
            email = options["user"].strip().lower()
            user = User.objects.filter(email__iexact=email).first()
            if user is not None:
                qs = qs.filter(Q(actor=user) | Q(actor_email_snapshot__iexact=email))
            else:
                qs = qs.filter(actor_email_snapshot__iexact=email)

        order = "created_at" if options["oldest_first"] else "-created_at"
        qs = qs.order_by(order)[: options["limit"]]

        events = list(qs)
        if not events:
            self.stdout.write("No audit events matched the supplied filters.")
            return

        for event in events:
            self._print_event(event)

        self.stdout.write("")
        self.stdout.write(f"Shown: {len(events)} event(s).")

    def _print_event(self, event: AuditEvent) -> None:
        self.stdout.write("=" * 70)
        self.stdout.write(f"id:         {event.pk}")
        self.stdout.write(f"when:       {event.created_at}")
        self.stdout.write(
            f"event:      {event.category}/{event.action}  success={event.success}"
        )
        self.stdout.write(
            f"actor:      {event.actor_email_snapshot or '-'}  "
            f"(FK pk={event.actor_id or '-'})"
        )
        self.stdout.write(f"ip:         {event.actor_ip or '-'}")
        ua = (event.actor_user_agent or "-")[:120]
        self.stdout.write(f"ua:         {ua}")
        self.stdout.write(f"request_id: {event.request_id or '-'}")
        self.stdout.write(
            f"target:     {event.target_type or '-'} / "
            f"{event.target_id or '-'} ({event.target_repr or '-'})"
        )
        if event.error_message:
            self.stdout.write(f"error:      {event.error_message}")
        if event.metadata:
            try:
                pretty = json.dumps(
                    event.metadata, indent=2, ensure_ascii=False, sort_keys=True
                )
            except (TypeError, ValueError):
                pretty = str(event.metadata)
            self.stdout.write(f"metadata:   {pretty}")
