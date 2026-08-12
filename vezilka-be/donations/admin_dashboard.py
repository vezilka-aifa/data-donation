"""Vezilka admin dashboard.

`callback` is wired into `UNFOLD["DASHBOARD_CALLBACK"]` (see
`vezilka_data_donations/settings.py`) and runs on every render of
`/admin/`. It builds the context that `donations/templates/admin/index.html`
consumes - period filter, summary cards, charts, and the six new widgets:

  1. Review queue counters (pending HW / Audio / OCR-completed-no-email)
  2. Per-dialect distribution of accepted submissions
  3. Top-10 contributors leaderboard
  4. Text pool health donut + stale-reservation release control
  5. OCR pipeline health
  6. Recent audit feed (permission-gated by `audit.view_auditevent`)

`release_stale_reservations_view` is the POST handler behind the
"Release stale now" button on widget #4 - it shells out to the existing
`donations.text_lifecycle.release_stale_text_reservations` helper.

Results are cached for 60 seconds per period to keep the index from
re-running ~10 aggregations on every navbar refresh.
"""

import json
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db.models import Avg, Count, F, Q, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from audit.models import AuditEvent

from .choices import (
    Dialect,
    OCRSubmissionStatus,
    SubmissionStatus,
    TextAvailabilityStatus,
)
from .models import (
    AudioSubmission,
    AvailableText,
    DonationReview,
    HandwrittenSubmission,
    OCRSubmission,
    RawTextDonation,
    RawTextDonationFile,
    ScannedTextCheck,
)
from .upload_limits import exclude_word_documents

# Donations open for community review (PENDING, fewer than the 10-review cap).
REVIEW_POOL_CAP = 10
from .text_lifecycle import release_stale_text_reservations

User = get_user_model()

PERIOD_MAP = {
    "week": (timedelta(weeks=1), TruncDate, "%Y-%m-%d"),
    "month": (timedelta(days=30), TruncDate, "%Y-%m-%d"),
    "year": (timedelta(days=365), TruncMonth, "%Y-%m"),
    "all": (None, TruncMonth, "%Y-%m"),
}

PERIODS = [
    ("week", "Last 7 days"),
    ("month", "Last 30 days"),
    ("year", "Last year"),
    ("all", "All time"),
]


def _time_filter(qs, period, field="created_at"):
    delta, _, _ = PERIOD_MAP.get(period, PERIOD_MAP["month"])
    if delta:
        return qs.filter(**{f"{field}__gte": timezone.now() - delta})
    return qs


def _time_series(qs, period, field="created_at"):
    _, trunc_fn, fmt = PERIOD_MAP.get(period, PERIOD_MAP["month"])
    rows = (
        _time_filter(qs, period, field)
        .annotate(bucket=trunc_fn(field))
        .values("bucket")
        .annotate(total=Count("id"))
        .order_by("bucket")
    )
    return [(r["bucket"].strftime(fmt), r["total"]) for r in rows if r["bucket"]]


def _stale_reservation_count():
    ttl_hours = max(1, int(getattr(settings, "TEXT_RESERVATION_TTL_HOURS", 24)))
    cutoff = timezone.now() - timedelta(hours=ttl_hours)
    return AvailableText.objects.filter(
        status=TextAvailabilityStatus.RESERVED,
        reserved_at__lt=cutoff,
    ).count()


def _dialect_distribution():
    """Top 12 dialects by count of accepted HW + Audio submissions, plus
    an "Other" bucket. Returns parallel `labels` / `data` arrays ready
    for Chart.js."""
    hw_counts = (
        HandwrittenSubmission.objects.filter(status=SubmissionStatus.ACCEPTED)
        .exclude(dialect__isnull=True)
        .values("dialect")
        .annotate(total=Count("id"))
    )
    audio_counts = (
        AudioSubmission.objects.filter(status=SubmissionStatus.ACCEPTED)
        .exclude(dialect__isnull=True)
        .values("dialect")
        .annotate(total=Count("id"))
    )
    combined = {}
    for row in list(hw_counts) + list(audio_counts):
        combined[row["dialect"]] = combined.get(row["dialect"], 0) + row["total"]

    if not combined:
        return {"labels": [], "data": []}

    dialect_label_map = {d.value: d.label for d in Dialect}
    sorted_items = sorted(combined.items(), key=lambda kv: kv[1], reverse=True)
    top = sorted_items[:12]
    other_total = sum(v for _, v in sorted_items[12:])
    labels = [dialect_label_map.get(k, k) for k, _ in top]
    data = [v for _, v in top]
    if other_total:
        labels.append("Other")
        data.append(other_total)
    return {"labels": labels, "data": data}


def _top_contributors(limit=10):
    rows = (
        User.objects.order_by("-leaderboard_points")
        .values(
            "id",
            "email",
            "username",
            "first_name",
            "last_name",
            "audio_points",
            "handwritten_points",
            "ocr_points",
            "leaderboard_points",
        )[:limit]
    )
    out = []
    for row in rows:
        if row["leaderboard_points"] <= 0:
            # Skip users with no contributions; the leaderboard widget is
            # for surfacing power users, not padding with zeroes.
            continue
        display_name = (
            f"{row['first_name']} {row['last_name']}".strip()
            or row["username"]
            or row["email"]
        )
        out.append(
            {
                "id": str(row["id"]),
                "display_name": display_name,
                "email": row["email"],
                "audio": row["audio_points"],
                "handwritten": row["handwritten_points"],
                "ocr": row["ocr_points"],
                "total": row["leaderboard_points"],
                "url": reverse(
                    "admin:authorization_user_change", args=[row["id"]]
                ),
            }
        )
    return out


def _top_reviewers(limit=10):
    rows = (
        User.objects.filter(review_points__gt=0)
        .order_by("-review_points")
        .values("id", "email", "username", "first_name", "last_name", "review_points")[
            :limit
        ]
    )
    out = []
    for row in rows:
        display_name = (
            f"{row['first_name']} {row['last_name']}".strip()
            or row["username"]
            or row["email"]
        )
        out.append(
            {
                "id": str(row["id"]),
                "display_name": display_name,
                "email": row["email"],
                "review_points": row["review_points"],
                "url": reverse("admin:authorization_user_change", args=[row["id"]]),
            }
        )
    return out


def _community_review_pool():
    """Donations still open for community review (PENDING, < cap reviews), per
    type - the backlog the reviewer scheduler is draining."""

    def _pool(model):
        return model.objects.filter(
            status=SubmissionStatus.PENDING, review_count__lt=REVIEW_POOL_CAP
        ).count()

    audio = _pool(AudioSubmission)
    handwritten = _pool(HandwrittenSubmission)
    # raw_text is reviewed per-document now, so the review state lives on the
    # files - count pending documents, not donations. Word docs are temporarily
    # hidden from review, so they're excluded here too (mirrors the scheduler).
    raw_text = exclude_word_documents(
        RawTextDonationFile.objects.filter(
            status=SubmissionStatus.PENDING, review_count__lt=REVIEW_POOL_CAP
        )
    ).count()
    return {
        "audio": audio,
        "handwritten": handwritten,
        "raw_text": raw_text,
        "total": audio + handwritten + raw_text,
    }


def _ocr_pipeline_health():
    now = timezone.now()
    last_24h = now - timedelta(hours=24)
    qs = OCRSubmission.objects.all()
    processing = qs.filter(status=OCRSubmissionStatus.PROCESSING).count()
    failed_24h = qs.filter(
        status=OCRSubmissionStatus.FAILED, updated_at__gte=last_24h
    ).count()
    completed_no_email = qs.filter(
        status=OCRSubmissionStatus.COMPLETED,
        completion_email_sent_at__isnull=True,
    ).count()
    avg_pages = qs.aggregate(avg=Avg("page_count"))["avg"] or 0
    return {
        "processing": processing,
        "failed_24h": failed_24h,
        "completed_no_email": completed_no_email,
        "avg_pages": round(avg_pages, 1),
    }


def _recent_audit_events(limit=20):
    return list(
        AuditEvent.objects.order_by("-created_at")[:limit].values(
            "id",
            "created_at",
            "category",
            "action",
            "actor_email_snapshot",
            "success",
            "target_repr",
        )
    )


def _status_pill(value, status_enum):
    """Translate an enum value to a CSS class fragment for status pills."""
    return f"vezilka-status-{value.replace('_', '-')}"


def _build_context(period):
    """Build the dashboard context (without `request`-dependent bits)."""
    if period not in PERIOD_MAP:
        period = "month"

    # --- Platform totals strip ---
    total_users = User.objects.count()
    total_texts = AvailableText.objects.count()
    texts_status_counts = {
        row["status"]: row["total"]
        for row in AvailableText.objects.values("status").annotate(
            total=Count("id")
        )
    }
    texts_available = texts_status_counts.get(
        TextAvailabilityStatus.AVAILABLE, 0
    )
    texts_reserved = texts_status_counts.get(
        TextAvailabilityStatus.RESERVED, 0
    )
    texts_locked = texts_status_counts.get(TextAvailabilityStatus.LOCKED, 0)
    texts_consumed = texts_status_counts.get(
        TextAvailabilityStatus.CONSUMED, 0
    )

    total_handwritten = _time_filter(HandwrittenSubmission.objects, period).count()
    total_audio = _time_filter(AudioSubmission.objects, period).count()
    total_ocr = _time_filter(OCRSubmission.objects, period).count()
    total_raw_text = _time_filter(RawTextDonation.objects, period).count()
    total_scanned_checks = _time_filter(
        ScannedTextCheck.objects, period, field="claimed_at"
    ).count()
    total_reviews = _time_filter(DonationReview.objects, period).count()

    # Community: groups / organizations (all-time) + onboarding completion.
    from groups.models import Group
    from organizations.models import Organization

    total_groups = Group.objects.count()
    total_organizations = Organization.objects.count()
    onboarded_users = User.objects.filter(
        onboarding_completed_at__isnull=False
    ).count()
    onboarding_rate = (
        round(onboarded_users * 100 / total_users) if total_users else 0
    )

    total_audio_duration = (
        _time_filter(AudioSubmission.objects, period).aggregate(
            total=Sum("audio_duration")
        )["total"]
        or 0
    )
    audio_hours = total_audio_duration // 3600
    audio_minutes = (total_audio_duration % 3600) // 60

    total_characters = (
        _time_filter(HandwrittenSubmission.objects, period).aggregate(
            total=Sum("character_length")
        )["total"]
        or 0
    ) + (
        _time_filter(AudioSubmission.objects, period).aggregate(
            total=Sum("character_length")
        )["total"]
        or 0
    )

    new_users = _time_filter(User.objects, period).count()

    # --- Widget 1: Review queue counters ---
    review_queue = {
        "handwritten": HandwrittenSubmission.objects.filter(
            status=SubmissionStatus.PENDING
        ).count(),
        "audio": AudioSubmission.objects.filter(
            status=SubmissionStatus.PENDING
        ).count(),
        "ocr": OCRSubmission.objects.filter(
            Q(status=OCRSubmissionStatus.COMPLETED)
            | Q(status=OCRSubmissionStatus.EDITED),
            completion_email_sent_at__isnull=True,
        ).count(),
    }

    # --- Submissions over time (stacked HW + Audio + OCR + raw-text + scanned) ---
    hw_series = _time_series(HandwrittenSubmission.objects, period)
    audio_series = _time_series(AudioSubmission.objects, period)
    ocr_series = _time_series(OCRSubmission.objects, period)
    raw_series = _time_series(RawTextDonation.objects, period)
    scanned_series = _time_series(ScannedTextCheck.objects, period, field="claimed_at")
    all_labels = sorted(
        set(label for label, _ in hw_series)
        | set(label for label, _ in audio_series)
        | set(label for label, _ in ocr_series)
        | set(label for label, _ in raw_series)
        | set(label for label, _ in scanned_series)
    )
    hw_map = dict(hw_series)
    audio_map = dict(audio_series)
    ocr_map = dict(ocr_series)
    raw_map = dict(raw_series)
    scanned_map = dict(scanned_series)
    submissions_chart = {
        "labels": all_labels,
        "handwritten": [hw_map.get(label, 0) for label in all_labels],
        "audio": [audio_map.get(label, 0) for label in all_labels],
        "ocr": [ocr_map.get(label, 0) for label in all_labels],
        "raw_text": [raw_map.get(label, 0) for label in all_labels],
        "scanned": [scanned_map.get(label, 0) for label in all_labels],
    }

    # --- Community review pool + top reviewers ---
    review_pool = _community_review_pool()
    top_reviewers = _top_reviewers()

    # --- User registrations (line) ---
    user_series = _time_series(User.objects, period)
    user_chart = {
        "labels": [label for label, _ in user_series],
        "data": [count for _, count in user_series],
    }

    # --- Widget 2: dialect distribution ---
    dialect_chart = _dialect_distribution()

    # --- Widget 3: top contributors ---
    top_contributors = _top_contributors()

    # --- Widget 4: text pool health ---
    text_pool_chart = {
        "labels": ["Available", "Reserved", "Locked", "Consumed"],
        "data": [texts_available, texts_reserved, texts_locked, texts_consumed],
    }
    stale_reservations = _stale_reservation_count()

    # --- Widget 5: OCR pipeline health ---
    ocr_health = _ocr_pipeline_health()

    # --- Char-count sparkline (last 30 days) ---
    cutoff = timezone.now() - timedelta(days=30)
    hw_chars_by_day = (
        HandwrittenSubmission.objects.filter(created_at__gte=cutoff)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(total=Sum("character_length"))
        .order_by("day")
    )
    audio_chars_by_day = (
        AudioSubmission.objects.filter(created_at__gte=cutoff)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(total=Sum("character_length"))
        .order_by("day")
    )
    chars_by_day = {}
    for row in list(hw_chars_by_day) + list(audio_chars_by_day):
        if row["day"] is None:
            continue
        key = row["day"].strftime("%Y-%m-%d")
        chars_by_day[key] = chars_by_day.get(key, 0) + (row["total"] or 0)
    sparkline_labels = sorted(chars_by_day.keys())
    sparkline_data = [chars_by_day[k] for k in sparkline_labels]

    return {
        "vezilka_dashboard": {
            "title": "Vezilka dashboard",
            "period": period,
            "periods": PERIODS,
            # Platform totals strip
            "total_users": total_users,
            "new_users": new_users,
            "total_texts": total_texts,
            "texts_available": texts_available,
            "texts_reserved": texts_reserved,
            "total_handwritten": total_handwritten,
            "total_audio": total_audio,
            "total_ocr": total_ocr,
            "total_raw_text": total_raw_text,
            "total_scanned_checks": total_scanned_checks,
            "total_reviews": total_reviews,
            "audio_hours": audio_hours,
            "audio_minutes": audio_minutes,
            "total_characters": total_characters,
            # Community totals
            "total_groups": total_groups,
            "total_organizations": total_organizations,
            "onboarded_users": onboarded_users,
            "onboarding_rate": onboarding_rate,
            # Review queue (admin) + community review pool
            "review_queue": review_queue,
            "review_pool": review_pool,
            "top_reviewers": top_reviewers,
            # Charts (JSON for Chart.js)
            "submissions_chart": json.dumps(submissions_chart),
            "user_chart": json.dumps(user_chart),
            "dialect_chart": json.dumps(dialect_chart),
            "text_pool_chart": json.dumps(text_pool_chart),
            "stale_reservations": stale_reservations,
            # Top contributors
            "top_contributors": top_contributors,
            # OCR pipeline health
            "ocr_health": ocr_health,
            # Sparkline
            "sparkline": json.dumps(
                {"labels": sparkline_labels, "data": sparkline_data}
            ),
            "release_stale_url": reverse(
                "vezilka-release-stale-reservations"
            ),
        }
    }


def callback(request, context):
    """Unfold DASHBOARD_CALLBACK entry-point."""
    period = request.GET.get("period", "month")
    if period not in PERIOD_MAP:
        period = "month"

    cache_key = f"vezilka:admin:dashboard:v1:{period}"
    dashboard_ctx = cache.get(cache_key)
    if dashboard_ctx is None:
        dashboard_ctx = _build_context(period)
        cache.set(cache_key, dashboard_ctx, timeout=60)

    # Permission-gated extension: audit feed. Always re-evaluated against the
    # request user so caching doesn't leak audit rows to unprivileged staff.
    if request.user.is_superuser or request.user.has_perm(
        "audit.view_auditevent"
    ):
        dashboard_ctx["vezilka_dashboard"]["recent_audit"] = (
            _recent_audit_events()
        )

    context.update(dashboard_ctx)
    return context


@staff_member_required
@require_POST
def release_stale_reservations_view(request):
    """POST handler behind the dashboard's "Release stale now" button."""
    released = release_stale_text_reservations()
    cache.delete_pattern("vezilka:admin:dashboard:v1:*") if hasattr(
        cache, "delete_pattern"
    ) else None
    messages.success(
        request, f"Released {released} stale text reservation(s)."
    )
    return HttpResponseRedirect(reverse("admin:index"))
