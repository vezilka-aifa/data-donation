"""Anonymous daily donation cap.

Anonymous actors may make at most ``settings.ANON_DONATION_DAILY_LIMIT`` (2)
donations per local day across audio + handwriting + raw-text - one shared
counter, enforced by EITHER an IP-hash count (server-authoritative, queried from
the existing submission rows) OR a per-browser cookie counter (catches IP
rotation; trivially cleared, which is why the IP count backs it up). The cookie
is set on the success response, so this lives as a view helper rather than a DRF
throttle (throttles run before the view and can't set response cookies).

Authenticated donors are never affected; OCR keeps its own separate caps.
"""

from django.conf import settings
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from .models import AudioSubmission, HandwrittenSubmission, RawTextDonation
from .reviews import get_client_ip
from .throttles import hash_client_ip

ANON_DAILY_LIMIT_CODE = "anon_daily_limit"
# Concise fallback; the FE renders the prominent register notice keyed on the
# code above. Standard Macedonian.
ANON_DAILY_LIMIT_DETAIL = (
    "Достигнавте дневен лимит за анонимни донации. Регистрирајте се за да "
    "продолжите. Лимитот се брои по мрежа, па споделена конекција може да го "
    "дели лимитот."
)


def _day_start():
    """Start of the current local day (Europe/Skopje) as an aware datetime."""
    now = timezone.localtime()
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _today_iso():
    return timezone.localtime().date().isoformat()


def count_anon_donations_today(ip_hash: str) -> int:
    """Anonymous donations from this IP-hash since local midnight, across the
    three capped flows. owner_ip_hash + created_at are indexed on each model."""
    if not ip_hash:
        return 0
    start = _day_start()
    total = 0
    for model in (AudioSubmission, HandwrittenSubmission, RawTextDonation):
        total += model.objects.filter(
            owner__isnull=True,
            owner_ip_hash=ip_hash,
            created_at__gte=start,
        ).count()
    return total


def read_anon_cookie_count(request) -> int:
    """This browser's donation count for *today* from the cookie (0 if missing,
    malformed, or stamped with a previous day)."""
    raw = request.COOKIES.get(settings.ANON_DONATION_COOKIE_NAME, "")
    if not raw or ":" not in raw:
        return 0
    count_str, _, day = raw.partition(":")
    if day != _today_iso():
        return 0
    try:
        return max(0, int(count_str))
    except ValueError:
        return 0


def _ip_hash_for(request):
    client_ip = get_client_ip(request)
    return hash_client_ip(client_ip) if client_ip else None


def anon_donation_block(request):
    """Return a 429 ``Response`` if this anonymous actor has hit the daily cap,
    else ``None``. Authenticated requests always pass."""
    if request.user.is_authenticated:
        return None
    limit = settings.ANON_DONATION_DAILY_LIMIT
    ip_count = count_anon_donations_today(_ip_hash_for(request))
    cookie_count = read_anon_cookie_count(request)
    if max(ip_count, cookie_count) >= limit:
        return Response(
            {"detail": ANON_DAILY_LIMIT_DETAIL, "code": ANON_DAILY_LIMIT_CODE},
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    return None


def set_anon_donation_cookie(request, response) -> None:
    """After a successful anonymous donation, bump the per-browser daily counter.
    JS-readable (httponly=False) so the FE can pre-warn how many remain."""
    new_count = read_anon_cookie_count(request) + 1
    response.set_cookie(
        key=settings.ANON_DONATION_COOKIE_NAME,
        value=f"{new_count}:{_today_iso()}",
        max_age=60 * 60 * 24,
        secure=settings.IS_PRODUCTION,
        httponly=False,
        samesite="Lax",
    )
