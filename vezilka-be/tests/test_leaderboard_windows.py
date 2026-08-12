"""Time-filtered leaderboard: windowed ranking sums awarded_points from the
submission rows by date (today/week/month), while `all` keeps the denormalized
fast path. Covers user + group boards, multi-source `total`, and exclusions."""

import uuid
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from donations.choices import SubmissionStatus
from donations.models import AudioSubmission, DonationReview
from groups.models import Group, GroupMembership

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _user(username, total=0, audio=0):
    u = User.objects.create_user(
        email=f"{username}@example.com", password="StrongPass!123",
        username=username, first_name="F", last_name="L",
    )
    if total or audio:
        u.total_points = total
        u.audio_points = audio
        u.save(update_fields=["total_points", "audio_points"])
    return u


def _audio(owner, points, days_ago=0):
    s = AudioSubmission.objects.create(
        owner=owner, digital_text="збор", status=SubmissionStatus.PENDING,
        audio_duration=1, awarded_points=points,
    )
    if days_ago:
        AudioSubmission.objects.filter(pk=s.pk).update(
            created_at=timezone.now() - timedelta(days=days_ago)
        )
    return s


def _board(period, metric="audio", scope="users"):
    base = {
        "users": "/api/leaderboard/",
        "groups": "/api/leaderboard/groups/",
    }[scope]
    cache.clear()
    return APIClient().get(
        f"{base}?metric={metric}&period={period}", secure=True
    ).data


# --- user board -------------------------------------------------------------

def test_window_excludes_old_submissions():
    a = _user("a")
    b = _user("b")
    _audio(a, 50, days_ago=0)     # today
    _audio(b, 100, days_ago=40)   # outside the month window
    data = _board("week")
    assert data["top"][0]["username"] == "a"
    assert data["top"][0]["points"] == 50
    assert all(r["username"] != "b" for r in data["top"])


def test_today_vs_month_window():
    a = _user("a")
    b = _user("b")
    _audio(a, 30, days_ago=0)     # today
    _audio(b, 80, days_ago=10)    # in month, not in today
    assert [r["username"] for r in _board("today")["top"]] == ["a"]
    month = _board("month")["top"]
    assert [r["username"] for r in month[:2]] == ["b", "a"]
    assert month[0]["points"] == 80


def test_total_includes_reviews_in_window():
    a = _user("a")
    DonationReview.objects.create(
        donation_type="audio", donation_id=uuid.uuid4(), reviewer=a,
        answers={}, awarded_points=7,
    )
    data = _board("today", metric="total")
    assert data["top"][0]["username"] == "a"
    assert data["top"][0]["points"] == 7


def test_inactive_user_excluded_from_window():
    a = _user("a")
    _audio(a, 99, days_ago=0)
    a.is_active = False
    a.save(update_fields=["is_active"])
    assert all(r["username"] != "a" for r in _board("today")["top"])


def test_all_period_uses_denormalized_and_exposes_points():
    _user("a", total=100, audio=100)
    _user("b", total=50, audio=50)
    data = _board("all", metric="total")
    assert [r["username"] for r in data["top"][:2]] == ["a", "b"]
    assert data["top"][0]["points"] == 100  # explicit points field on all-period


# --- group board ------------------------------------------------------------

def test_group_window_sums_member_points():
    a = _user("a")
    b = _user("b")
    g = Group.objects.create(name="Тим", owner=a)
    GroupMembership.objects.create(group=g, user=a)
    GroupMembership.objects.create(group=g, user=b)
    _audio(a, 20, days_ago=0)
    _audio(b, 30, days_ago=2)     # both inside the week
    data = _board("week", scope="groups")
    assert data["top"][0]["name"] == "Тим"
    assert data["top"][0]["points"] == 50
