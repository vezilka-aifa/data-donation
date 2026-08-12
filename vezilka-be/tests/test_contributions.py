"""Contribution heatmap: per-day counts across all contribution types (incl.
reviews + scanned-check claimed_at), streaks, and the own/public endpoints."""

import datetime
import uuid

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from donations.models import (
    AudioSubmission,
    DonationReview,
    HandwrittenSubmission,
    ScannedTextCheck,
    ScannedTextDocument,
)

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _user(username="donor"):
    return User.objects.create_user(
        email=f"{username}@example.com", password="StrongPass!123",
        username=username, first_name="F", last_name="L",
    )


def _backdate(obj, field, day):
    """Move an auto_now_add timestamp to local noon on `day` (bypasses
    auto_now_add via .update)."""
    dt = timezone.make_aware(datetime.datetime.combine(day, datetime.time(12, 0)))
    type(obj).objects.filter(pk=obj.pk).update(**{field: dt})


def test_me_requires_auth():
    res = APIClient().get("/api/users/me/contributions/", secure=True)
    assert res.status_code == 401


def test_counts_per_day_across_types_and_streak():
    u = _user()
    today = timezone.localdate()
    yesterday = today - datetime.timedelta(days=1)

    # Today: audio + review + scanned-check (via claimed_at).
    AudioSubmission.objects.create(owner=u, digital_text="zbor", status="pending", audio_duration=1)
    DonationReview.objects.create(
        donation_type="audio", donation_id=uuid.uuid4(), reviewer=u,
        answers={}, awarded_points=0,
    )
    doc = ScannedTextDocument.objects.create(
        title="Док", source_file="scanned_text_pool/source/x.pdf", page_count=1,
    )
    ScannedTextCheck.objects.create(
        document=doc, owner=u, claimed_page_indices=[0],
        expires_at=timezone.now() + datetime.timedelta(hours=1),
    )
    # Yesterday: a handwritten submission (backdated).
    hw = HandwrittenSubmission.objects.create(owner=u, digital_text="dva zbora", status="pending")
    _backdate(hw, "created_at", yesterday)

    c = APIClient()
    c.force_authenticate(u)
    res = c.get("/api/users/me/contributions/", secure=True)
    assert res.status_code == 200
    data = res.data
    assert data["days"][today.isoformat()] == 3  # audio + review + scanned
    assert data["days"][yesterday.isoformat()] == 1  # handwritten
    assert data["total"] == 4
    assert data["current_streak"] == 2  # today + yesterday
    assert data["longest_streak"] >= 2


def test_streak_survives_empty_today_if_yesterday_active():
    u = _user()
    yesterday = timezone.localdate() - datetime.timedelta(days=1)
    a = AudioSubmission.objects.create(owner=u, digital_text="x", status="pending", audio_duration=1)
    _backdate(a, "created_at", yesterday)
    c = APIClient()
    c.force_authenticate(u)
    data = c.get("/api/users/me/contributions/", secure=True).data
    # Nothing today, but yesterday active → streak still counts (1).
    assert data["current_streak"] == 1


def test_public_contributions_and_inactive_404():
    u = _user("publicdonor")
    AudioSubmission.objects.create(owner=u, digital_text="x", status="pending", audio_duration=1)
    anon = APIClient()
    res = anon.get(f"/api/users/by-username/{u.username}/contributions/", secure=True)
    assert res.status_code == 200
    assert res.data["total"] == 1
    assert "current_streak" in res.data

    u.is_active = False
    u.save(update_fields=["is_active"])
    cache.clear()
    res2 = anon.get(f"/api/users/by-username/{u.username}/contributions/", secure=True)
    assert res2.status_code == 404
