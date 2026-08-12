"""Anonymous daily donation cap (audio + handwriting + raw-text, shared 2/day),
enforced by IP-hash OR a per-browser cookie. Authenticated donors are exempt.
"""

from datetime import timedelta

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, override_settings
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.test import APIClient

from donations.anon_donation_gate import (
    anon_donation_block,
    count_anon_donations_today,
    read_anon_cookie_count,
    set_anon_donation_cookie,
)
from donations.choices import SubmissionStatus
from donations.models import AudioSubmission, HandwrittenSubmission, RawTextDonation
from donations.throttles import hash_client_ip

User = get_user_model()
pytestmark = pytest.mark.django_db

IP = "203.0.113.5"
H = hash_client_ip(IP)


def _today():
    return timezone.localtime().date().isoformat()


def _anon_req(cookies=None, ip=IP, user=None):
    req = RequestFactory().post("/x", REMOTE_ADDR=ip)
    req.user = user or AnonymousUser()
    req.COOKIES = cookies or {}
    return req


def _audio_rows(ip_hash, n=1, when=None):
    for _ in range(n):
        row = AudioSubmission.objects.create(
            owner=None, owner_ip_hash=ip_hash, digital_text="збор",
            status=SubmissionStatus.PENDING, audio_duration=1,
        )
        if when is not None:
            AudioSubmission.objects.filter(pk=row.pk).update(created_at=when)


def _raw_rows(ip_hash, n=1):
    for _ in range(n):
        RawTextDonation.objects.create(
            owner=None, owner_ip_hash=ip_hash, status=SubmissionStatus.PENDING,
        )


# --- counting ---------------------------------------------------------------

def test_count_spans_models_and_today_only():
    _audio_rows(H, 1)
    _raw_rows(H, 1)
    HandwrittenSubmission.objects.create(
        owner=None, owner_ip_hash=H, digital_text="збор",
        status=SubmissionStatus.PENDING, image_file="handwritten_submissions/x.jpg",
    )
    _audio_rows(H, 1, when=timezone.now() - timedelta(days=1))  # yesterday: excluded
    assert count_anon_donations_today(H) == 3


def test_count_ignores_owned_and_other_ip():
    AudioSubmission.objects.create(
        owner=_user_owned(), owner_ip_hash=H, digital_text="збор",
        status=SubmissionStatus.PENDING, audio_duration=1,
    )
    _audio_rows(hash_client_ip("198.51.100.1"), 2)  # different IP
    assert count_anon_donations_today(H) == 0


def _user_owned():
    return User.objects.create_user(
        email="owned@example.com", password="StrongPass!123",
        username="owned", first_name="F", last_name="L",
    )


# --- the gate ---------------------------------------------------------------

@override_settings(ANON_DONATION_DAILY_LIMIT=2)
def test_block_none_under_limit():
    _audio_rows(H, 1)
    assert anon_donation_block(_anon_req()) is None


@override_settings(ANON_DONATION_DAILY_LIMIT=2)
def test_block_at_limit_by_ip():
    _audio_rows(H, 2)
    resp = anon_donation_block(_anon_req())
    assert resp is not None
    assert resp.status_code == 429
    assert resp.data["code"] == "anon_daily_limit"


@override_settings(ANON_DONATION_DAILY_LIMIT=2)
def test_block_counts_across_models():
    _audio_rows(H, 1)
    _raw_rows(H, 1)  # 1 + 1 == limit
    assert anon_donation_block(_anon_req()) is not None


@override_settings(ANON_DONATION_DAILY_LIMIT=2)
def test_cookie_only_trips_even_with_fresh_ip():
    req = _anon_req(
        cookies={settings.ANON_DONATION_COOKIE_NAME: f"2:{_today()}"},
        ip="198.51.100.9",  # an IP with zero donations
    )
    resp = anon_donation_block(req)
    assert resp is not None and resp.data["code"] == "anon_daily_limit"


@override_settings(ANON_DONATION_DAILY_LIMIT=2)
def test_authenticated_never_blocked():
    user = User.objects.create_user(
        email="auth@example.com", password="StrongPass!123",
        username="auth", first_name="F", last_name="L",
    )
    _audio_rows(H, 5)  # plenty of anon rows on this IP, but the actor is authed
    assert anon_donation_block(_anon_req(user=user)) is None


@override_settings(ANON_DONATION_DAILY_LIMIT=2)
def test_yesterday_rows_do_not_count():
    _audio_rows(H, 2, when=timezone.now() - timedelta(days=1))
    assert anon_donation_block(_anon_req()) is None


@override_settings(ANON_DONATION_DAILY_LIMIT=2)
def test_stale_cookie_does_not_count():
    yesterday = (timezone.localtime() - timedelta(days=1)).date().isoformat()
    req = _anon_req(cookies={settings.ANON_DONATION_COOKIE_NAME: f"9:{yesterday}"})
    assert anon_donation_block(req) is None


# --- cookie helpers ---------------------------------------------------------

def test_read_cookie_count():
    req = _anon_req(cookies={settings.ANON_DONATION_COOKIE_NAME: f"1:{_today()}"})
    assert read_anon_cookie_count(req) == 1


def test_set_cookie_increments_for_today():
    req = _anon_req(cookies={settings.ANON_DONATION_COOKIE_NAME: f"1:{_today()}"})
    resp = Response()
    set_anon_donation_cookie(req, resp)
    cookie = resp.cookies[settings.ANON_DONATION_COOKIE_NAME]
    assert cookie.value == f"2:{_today()}"


# --- endpoint integration ---------------------------------------------------

@override_settings(ANON_DONATION_DAILY_LIMIT=2)
def test_raw_text_endpoint_blocks_anon_over_cap():
    # APIClient's default REMOTE_ADDR is 127.0.0.1; seed two prior anon donations
    # from that IP so the gate trips before any file processing.
    _raw_rows(hash_client_ip("127.0.0.1"), 2)
    upload = SimpleUploadedFile("a.pdf", b"%PDF-1.4 test", content_type="application/pdf")
    res = APIClient().post(
        "/api/donations/raw-text/", {"files": upload}, format="multipart", secure=True
    )
    assert res.status_code == 429
    assert res.data["code"] == "anon_daily_limit"
