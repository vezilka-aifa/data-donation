"""Informational PII question on raw-text review.

The "contains personal data" question is collected + stored on the review but
never counts toward the accept/reject tally, and is cutoff-gated on
settings.PII_REVIEW_QUESTION_SINCE so older donations are never asked it.
"""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from donations.choices import SubmissionStatus
from donations.models import DonationReview, RawTextDonation, RawTextDonationFile
from donations.review_questions import REVIEW_QUESTIONS

User = get_user_model()
pytestmark = pytest.mark.django_db

PII = "contains_personal_data"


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


def _raw_text(owner=None, created_at=None):
    d = RawTextDonation.objects.create(owner=owner, status=SubmissionStatus.PENDING)
    f = RawTextDonationFile.objects.create(
        donation=d, file="raw_text_donations/x.pdf", original_filename="x.pdf",
        mime_type="application/pdf", size_bytes=100, page_count=2, position=0,
    )
    if created_at is not None:
        # .update() bypasses auto_now_add so we can place the unit before/after
        # the cutoff. The raw_text unit reads created_at from the parent.
        RawTextDonation.objects.filter(pk=d.pk).update(created_at=created_at)
        d.refresh_from_db()
    return d, f


def _scoring_answers(preferred=True, **overrides):
    out = {
        qid: (pref if preferred else not pref)
        for qid, pref in REVIEW_QUESTIONS["raw_text"].items()
    }
    out.update(overrides)
    return out


def _post(client, donation, f, answers):
    return client.post(
        "/api/review/",
        {
            "donation_type": "raw_text",
            "donation_id": str(donation.id),
            "file_id": f.id,
            "answers": answers,
        },
        format="json", secure=True,
    )


# --- cutoff gating in the next payload --------------------------------------

def test_next_payload_flags_pii_after_cutoff():
    since = timezone.now() - timedelta(days=1)
    with override_settings(PII_REVIEW_QUESTION_SINCE=since):
        _raw_text(owner=_user("a"))  # created now → after cutoff
        res = _client(_user("b")).get("/api/review/next/?type=raw_text", secure=True)
        assert res.data["donation"]["collect_pii_question"] is True


def test_next_payload_no_pii_before_cutoff():
    since = timezone.now()
    with override_settings(PII_REVIEW_QUESTION_SINCE=since):
        _raw_text(owner=_user("a"), created_at=since - timedelta(days=5))
        res = _client(_user("b")).get("/api/review/next/?type=raw_text", secure=True)
        assert res.data["donation"]["collect_pii_question"] is False


def test_next_payload_no_pii_when_unset():
    with override_settings(PII_REVIEW_QUESTION_SINCE=None):
        _raw_text(owner=_user("a"))
        res = _client(_user("b")).get("/api/review/next/?type=raw_text", secure=True)
        assert res.data["donation"]["collect_pii_question"] is False


# --- validation depends on the unit's cutoff status -------------------------

def test_pii_required_after_cutoff():
    since = timezone.now() - timedelta(days=1)
    with override_settings(PII_REVIEW_QUESTION_SINCE=since):
        d, f = _raw_text(owner=_user("a"))
        # Without the PII key the exact-set check fails.
        res = _post(_client(_user("b")), d, f, _scoring_answers())
        assert res.status_code == 400 and res.data["code"] == "bad_answers_keys"
        # With it, the review is accepted and stored.
        res = _post(_client(_user("c")), d, f, _scoring_answers(**{PII: False}))
        assert res.status_code == 201


def test_pii_rejected_before_cutoff():
    since = timezone.now()
    with override_settings(PII_REVIEW_QUESTION_SINCE=since):
        d, f = _raw_text(owner=_user("a"), created_at=since - timedelta(days=5))
        # The old 4-question set is accepted for a pre-cutoff unit.
        assert _post(_client(_user("b")), d, f, _scoring_answers()).status_code == 201
        # Adding the PII key to a pre-cutoff unit is an extra-key rejection.
        res = _post(_client(_user("c")), d, f, _scoring_answers(**{PII: True}))
        assert res.status_code == 400 and res.data["code"] == "bad_answers_keys"


# --- stored but never scored ------------------------------------------------

def test_pii_stored_but_not_tallied_or_scored():
    since = timezone.now() - timedelta(days=1)
    with override_settings(PII_REVIEW_QUESTION_SINCE=since):
        d, f = _raw_text(owner=_user("donor"))
        # 7 preferred scoring reviews (PII answers mixed) → accept regardless of PII.
        for i in range(7):
            res = _post(
                _client(_user(f"r{i}")), d, f,
                _scoring_answers(**{PII: i % 2 == 0}),
            )
            assert res.status_code == 201
        f.refresh_from_db()
        assert f.status == SubmissionStatus.ACCEPTED
        # The tally holds only the 4 scoring categories - never the PII key.
        assert PII not in f.review_answer_tallies
        assert set(f.review_answer_tallies) == set(REVIEW_QUESTIONS["raw_text"])
        # ...but the answer IS persisted on the review row.
        rev = DonationReview.objects.filter(
            donation_type="raw_text", reviewed_file=f
        ).first()
        assert PII in rev.answers
