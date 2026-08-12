"""GitHub-style contribution heatmap data for a user: per-day counts of every
contribution (audio / handwriting / OCR / raw-text / scanned-text checks /
community reviews) over the last ~53 weeks, plus current & longest streak.

Day bucketing is timezone-aware (settings.TIME_ZONE, USE_TZ=True) via the
`__date` lookup + TruncDate, so squares align with the donor's local day.
"""

from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import (
    AudioSubmission,
    DonationReview,
    HandwrittenSubmission,
    OCRSubmission,
    RawTextDonation,
    ScannedTextCheck,
)

DEFAULT_WEEKS = 53

# (model, owner-FK kwarg, created-at field). ScannedTextCheck has no created_at
# (claimed_at is when the work was taken on); DonationReview is keyed by reviewer.
_SOURCES = (
    (AudioSubmission, "owner", "created_at"),
    (HandwrittenSubmission, "owner", "created_at"),
    (OCRSubmission, "owner", "created_at"),
    (RawTextDonation, "owner", "created_at"),
    (ScannedTextCheck, "owner", "claimed_at"),
    (DonationReview, "reviewer", "created_at"),
)


def compute_contributions(user, weeks: int = DEFAULT_WEEKS) -> dict:
    today = timezone.localdate()
    raw_start = today - timedelta(days=weeks * 7 - 1)
    # Align the window start to the Sunday on/before it so the heatmap renders
    # in full week columns (Python weekday: Mon=0..Sun=6 → days-since-Sunday).
    start = raw_start - timedelta(days=(raw_start.weekday() + 1) % 7)

    counts = {}  # date -> int
    for model, owner_kwarg, date_field in _SOURCES:
        rows = (
            model.objects.filter(
                **{owner_kwarg: user, f"{date_field}__date__gte": start}
            )
            .annotate(day=TruncDate(date_field))
            .values("day")
            .annotate(c=Count("id"))
        )
        for row in rows:
            day = row["day"]
            if day is None or day > today:
                continue
            counts[day] = counts.get(day, 0) + row["c"]

    one = timedelta(days=1)

    def has(day):
        return counts.get(day, 0) > 0

    # Current streak: consecutive days with activity ending today - or ending
    # yesterday if today is still empty, so the streak doesn't "break" mid-day.
    cursor = today
    if not has(today) and has(today - one):
        cursor = today - one
    current_streak = 0
    while has(cursor):
        current_streak += 1
        cursor -= one

    # Longest streak in the window.
    longest_streak = 0
    run = 0
    day = start
    while day <= today:
        if has(day):
            run += 1
            longest_streak = max(longest_streak, run)
        else:
            run = 0
        day += one

    return {
        "start": start.isoformat(),
        "end": today.isoformat(),
        "days": {day.isoformat(): c for day, c in counts.items()},
        "total": sum(counts.values()),
        "current_streak": current_streak,
        "longest_streak": longest_streak,
    }
