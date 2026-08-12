"""Windowed (time-filtered) leaderboard aggregation.

The default leaderboards rank by the denormalized cumulative ``User.*_points``.
A time filter (today / week / month) instead sums ``awarded_points`` from the
actual submission/review rows by date. Reuses the
``(model, owner_kwarg, date_field)`` source mapping from
``contributions._SOURCES`` (Sum awarded_points instead of Count), with the same
tz-aware ``{date_field}__date__gte`` filter.

The all-time period uses the denormalized fast path - this module only handles
the finite rolling windows. The per-(metric, period) map is cached in Redis so
the donor + group + org boards share one build per request burst.
"""

from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db.models import Sum
from django.utils import timezone

from .models import (
    AudioSubmission,
    DonationReview,
    HandwrittenSubmission,
    OCRSubmission,
    RawTextDonation,
    ScannedTextCheck,
)

# Finite rolling windows (local Europe/Skopje days). "all" → denormalized path.
WINDOW_PERIODS = ("today", "week", "month")

# All six point sources: (model, owner_kwarg, date_field). Mirrors
# contributions._SOURCES (ScannedTextCheck has no created_at; DonationReview is
# keyed by the reviewer).
_ALL_SOURCES = (
    (AudioSubmission, "owner", "created_at"),
    (HandwrittenSubmission, "owner", "created_at"),
    (OCRSubmission, "owner", "created_at"),
    (RawTextDonation, "owner", "created_at"),
    (ScannedTextCheck, "owner", "claimed_at"),
    (DonationReview, "reviewer", "created_at"),
)

# metric → the single model that backs it; `total` (and unknown) → all sources.
# Mirrors LeaderboardView._METRIC_TO_FIELD.
_METRIC_MODEL = {
    "audio": AudioSubmission,
    "handwritten": HandwrittenSubmission,
    "ocr": OCRSubmission,
    "scanned_text": ScannedTextCheck,
    "raw_text": RawTextDonation,
}


def _sources_for(metric):
    model = _METRIC_MODEL.get(metric)
    if model is None:  # "total" or unknown
        return _ALL_SOURCES
    return tuple(s for s in _ALL_SOURCES if s[0] is model)


def window_start(period):
    """Local start date for a finite window, or None for all-time / unknown."""
    if period not in WINDOW_PERIODS:
        return None
    today = timezone.localdate()
    if period == "today":
        return today
    if period == "week":
        return today - timedelta(days=6)
    return today - timedelta(days=29)  # month


def points_by_user(metric, period):
    """``{user_id: windowed_points}`` for this metric over the finite window.

    Empty dict for all-time / unknown periods (callers use the denormalized
    path). Cached ~60s so the donor + group + org boards share one build.
    """
    start = window_start(period)
    if start is None:
        return {}

    cache_key = f"vezilka:lb:win:{metric}:{period}:v1"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    agg = {}
    for model, owner_kwarg, date_field in _sources_for(metric):
        rows = (
            model.objects.filter(**{f"{date_field}__date__gte": start})
            .values(owner_kwarg)
            .annotate(p=Sum("awarded_points"))
        )
        for r in rows:
            uid = r[owner_kwarg]
            if uid is None:
                continue
            agg[uid] = agg.get(uid, 0) + int(r["p"] or 0)

    ttl = int(getattr(settings, "LEADERBOARD_WINDOW_CACHE_SECONDS", 60))
    cache.set(cache_key, agg, ttl)
    return agg
