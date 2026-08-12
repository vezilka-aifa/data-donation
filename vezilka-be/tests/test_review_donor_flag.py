"""The review `next` payload exposes a single donor_is_anonymous bit (anon vs
registered) - never identity - resolved from the submission owner (audio/
handwritten) or the parent donation owner (raw_text).
"""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from donations.choices import SubmissionStatus
from donations.models import (
    AudioSubmission,
    HandwrittenSubmission,
    RawTextDonation,
    RawTextDonationFile,
)

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _user(u):
    return User.objects.create_user(
        email=f"{u}@example.com", password="StrongPass!123",
        username=u, first_name="F", last_name="L",
    )


def _client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def _audio(owner=None):
    return AudioSubmission.objects.create(
        owner=owner, digital_text="збор збор", status=SubmissionStatus.PENDING,
        audio_duration=2,
    )


def _handwritten(owner=None):
    return HandwrittenSubmission.objects.create(
        owner=owner, digital_text="збор збор", status=SubmissionStatus.PENDING,
        image_file="handwritten_submissions/x.jpg",
    )


def _raw_text(owner=None):
    d = RawTextDonation.objects.create(owner=owner, status=SubmissionStatus.PENDING)
    RawTextDonationFile.objects.create(
        donation=d, file="raw_text_donations/x.pdf", original_filename="x.pdf",
        mime_type="application/pdf", size_bytes=100, page_count=1, position=0,
    )
    return d


def _next(reviewer, type_):
    return _client(reviewer).get(
        f"/api/review/next/?type={type_}", secure=True
    ).data["donation"]


def test_audio_anonymous_donor_flagged():
    _audio(owner=None)
    assert _next(_user("b"), "audio")["donor_is_anonymous"] is True


def test_audio_registered_donor_flagged():
    _audio(owner=_user("a"))
    assert _next(_user("b"), "audio")["donor_is_anonymous"] is False


def test_handwritten_registered_donor_flagged():
    _handwritten(owner=_user("a"))
    assert _next(_user("b"), "handwritten")["donor_is_anonymous"] is False


def test_raw_text_uses_parent_owner():
    _raw_text(owner=None)
    assert _next(_user("b"), "raw_text")["donor_is_anonymous"] is True
