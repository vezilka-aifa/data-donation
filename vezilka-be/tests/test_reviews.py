"""Community donation review: eligibility rules, per-question finalization,
reviewer points, scheduler ordering, answer validation, and review-scoped media
gating. The decision is derived from the questionnaire answers (no accept/reject
vote): each question is a category that passes at 7 preferred answers; a donation
accepts only when all categories pass and rejects once any one can't reach 7."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from donations.choices import DonationReviewType, SubmissionStatus
from donations.leaderboard_points import sync_audio_submission_points
from donations.models import (
    AudioSubmission,
    DonationReview,
    RawTextDonation,
    RawTextDonationFile,
)
from donations.review_questions import REVIEW_QUESTIONS
from donations.reviews import submit_review
from donations.throttles import hash_client_ip

User = get_user_model()
pytestmark = pytest.mark.django_db

LOCAL_IP_HASH = hash_client_ip("127.0.0.1")  # APIClient default REMOTE_ADDR


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _user(username):
    return User.objects.create_user(
        email=f"{username}@example.com", password="StrongPass!123",
        username=username, first_name="F", last_name="L",
    )


def _client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def _audio(owner=None, words=20, ip_hash=None):
    return AudioSubmission.objects.create(
        owner=owner,
        digital_text=" ".join(["збор"] * words),
        status=SubmissionStatus.PENDING,
        owner_ip_hash=ip_hash,
        audio_duration=5,
    )


def _answers(donation_type, preferred=True, **overrides):
    """Full answers payload for `donation_type`. `preferred=True` makes every
    answer the preferred one; pass `qid=<bool>` overrides to flip specific ones."""
    out = {
        qid: (pref if preferred else not pref)
        for qid, pref in REVIEW_QUESTIONS[donation_type].items()
    }
    out.update(overrides)
    return out


def _review(unit, user, donation_type=DonationReviewType.AUDIO, **answer_overrides):
    """Drive one review through the engine. `unit` is the review unit object -
    the submission for audio/handwritten, a RawTextDonationFile for raw_text."""
    return submit_review(
        donation_type=donation_type, review_unit_id=unit.pk, user=user,
        reviewer_ip_hash=None, answers=_answers(donation_type, **answer_overrides),
    )


def _raw_text(owner=None, n_files=1, pages=2, ip_hash=None):
    """A raw-text donation with n_files PDF documents (pages each → 10*pages pts)."""
    donation = RawTextDonation.objects.create(
        owner=owner, status=SubmissionStatus.PENDING, owner_ip_hash=ip_hash,
    )
    files = [
        RawTextDonationFile.objects.create(
            donation=donation, file=f"raw_text_donations/x{i}.pdf",
            original_filename=f"x{i}.pdf", mime_type="application/pdf",
            size_bytes=100, page_count=pages, position=i,
        )
        for i in range(n_files)
    ]
    return donation, files


# --- eligibility ------------------------------------------------------------

def test_cannot_review_own_donation():
    a = _user("a")
    sub = _audio(owner=a)
    # Not surfaced by the scheduler...
    res = _client(a).get("/api/review/next/?type=audio", secure=True)
    assert res.status_code == 200 and res.data["donation"] is None
    # ...and rejected on direct submit.
    res = _client(a).post(
        "/api/review/",
        {"donation_type": "audio", "donation_id": str(sub.id), "answers": _answers("audio")},
        format="json", secure=True,
    )
    assert res.status_code == 403 and res.data["code"] == "own_donation"


def test_cannot_review_same_ip():
    a = _user("a")
    b = _user("b")
    sub = _audio(owner=a, ip_hash=LOCAL_IP_HASH)  # donor shares the reviewer's IP
    res = _client(b).get("/api/review/next/?type=audio", secure=True)
    assert res.data["donation"] is None
    res = _client(b).post(
        "/api/review/",
        {"donation_type": "audio", "donation_id": str(sub.id), "answers": _answers("audio")},
        format="json", secure=True,
    )
    assert res.status_code == 403 and res.data["code"] == "same_ip"


def test_cannot_review_twice():
    a = _user("a")
    b = _user("b")
    sub = _audio(owner=a)
    payload = {"donation_type": "audio", "donation_id": str(sub.id), "answers": _answers("audio")}
    assert _client(b).post("/api/review/", payload, format="json", secure=True).status_code == 201
    dup = _client(b).post("/api/review/", payload, format="json", secure=True)
    assert dup.status_code == 409 and dup.data["code"] == "duplicate"


# --- answer validation ------------------------------------------------------

def test_missing_answers_rejected():
    sub = _audio(owner=_user("a"))
    res = _client(_user("b")).post(
        "/api/review/",
        {"donation_type": "audio", "donation_id": str(sub.id)},
        format="json", secure=True,
    )
    assert res.status_code == 400 and res.data["code"] == "bad_answers"


def test_missing_question_key_rejected():
    sub = _audio(owner=_user("a"))
    answers = _answers("audio")
    answers.pop("good_quality")  # drop a required question
    res = _client(_user("b")).post(
        "/api/review/",
        {"donation_type": "audio", "donation_id": str(sub.id), "answers": answers},
        format="json", secure=True,
    )
    assert res.status_code == 400 and res.data["code"] == "bad_answers_keys"


def test_extra_question_key_rejected():
    sub = _audio(owner=_user("a"))
    answers = _answers("audio")
    answers["bogus"] = True  # not a question for this type
    res = _client(_user("b")).post(
        "/api/review/",
        {"donation_type": "audio", "donation_id": str(sub.id), "answers": answers},
        format="json", secure=True,
    )
    assert res.status_code == 400 and res.data["code"] == "bad_answers_keys"


def test_non_boolean_answer_rejected():
    sub = _audio(owner=_user("a"))
    answers = _answers("audio")
    answers["macedonian"] = 1  # truthy int, not a bool
    res = _client(_user("b")).post(
        "/api/review/",
        {"donation_type": "audio", "donation_id": str(sub.id), "answers": answers},
        format="json", secure=True,
    )
    assert res.status_code == 400 and res.data["code"] == "bad_answer_value"


# --- points -----------------------------------------------------------------

def test_anonymous_donation_pays_reviewer_35pct():
    b = _user("b")
    sub = _audio(owner=None, words=20)  # anon donor → donor gets 0
    res = _client(b).post(
        "/api/review/",
        {"donation_type": "audio", "donation_id": str(sub.id), "answers": _answers("audio")},
        format="json", secure=True,
    )
    assert res.status_code == 201
    assert res.data["awarded_points"] == 7  # round(0.35 * 20)
    b.refresh_from_db()
    assert b.review_points == 7
    assert b.total_points == 7


# --- finalization (per-question) --------------------------------------------

def test_accepts_at_seven_unanimous_preferred():
    donor = _user("donor")
    sub = _audio(owner=donor, words=20)
    for i in range(7):
        _review(sub, _user(f"r{i}"))  # all preferred
    sub.refresh_from_db()
    assert sub.status == SubmissionStatus.ACCEPTED
    assert sub.review_answer_tallies == {q: 7 for q in REVIEW_QUESTIONS["audio"]}


def test_pending_until_all_four_categories_pass():
    donor = _user("donor")
    sub = _audio(owner=donor, words=20)
    # 6 fully-preferred reviews: every category at 6.
    for i in range(6):
        _review(sub, _user(f"r{i}"))
    # 7th review flips good_quality: 3 categories hit 7, good_quality stays at 6.
    _review(sub, _user("r6"), good_quality=False)
    sub.refresh_from_db()
    assert sub.status == SubmissionStatus.PENDING  # not all four passed yet
    assert sub.review_answer_tallies["good_quality"] == 6
    # 8th fully-preferred review pushes good_quality to 7 → all pass → accepted.
    _review(sub, _user("r7"))
    sub.refresh_from_db()
    assert sub.status == SubmissionStatus.ACCEPTED


def test_rejects_when_one_category_gets_four_nonpreferred():
    donor = _user("donor")
    sub = _audio(owner=donor, words=20)
    sync_audio_submission_points(sub)  # donor credited instantly on submit
    donor.refresh_from_db()
    assert donor.audio_points == 20

    # Four reviewers answer `macedonian` non-preferred (others preferred). After
    # the 4th, macedonian can reach at most 6 of 10 → unreachable → rejected.
    for i in range(4):
        _review(sub, _user(f"r{i}"), macedonian=False)
    sub.refresh_from_db()
    assert sub.status == SubmissionStatus.REJECTED
    donor.refresh_from_db()
    assert donor.audio_points == 0  # revoked by the terminal sync


def test_contains_nsfw_is_no_preferred():
    """contains_nsfw is the negative-phrased question: answering YES (True) is the
    non-preferred answer, so four such reviews make it unreachable -> rejected."""
    assert REVIEW_QUESTIONS["audio"]["contains_nsfw"] is False  # preferred = no
    sub = _audio(owner=_user("donor"), words=20)
    for i in range(4):
        _review(sub, _user(f"r{i}"), contains_nsfw=True)  # "yes, it's NSFW" = bad
    sub.refresh_from_db()
    assert sub.status == SubmissionStatus.REJECTED
    assert sub.review_answer_tallies.get("contains_nsfw", 0) == 0  # no preferred answers


# --- late reviews (no reservation: decided units still credit) --------------

def test_late_review_after_accept_credits_reviewer_and_freezes_unit():
    donor = _user("donor")
    sub = _audio(owner=donor, words=20)
    for i in range(7):
        _review(sub, _user(f"r{i}"))  # accepted at 7 unanimous-preferred
    sub.refresh_from_db()
    assert sub.status == SubmissionStatus.ACCEPTED
    snap_count, snap_tally = sub.review_count, dict(sub.review_answer_tallies)
    donor.refresh_from_db()
    donor_points = donor.audio_points

    late = _user("late")
    res = _review(sub, late)
    # Recorded + credited, even though the unit is already decided.
    assert res["already_decided"] is True
    assert res["donation_status"] == SubmissionStatus.ACCEPTED
    assert res["awarded_points"] == 7  # round(0.35 * 20), outcome-independent
    late.refresh_from_db()
    assert late.review_points == 7
    assert DonationReview.objects.filter(
        donation_type="audio", donation_id=sub.id, reviewer=late
    ).exists()
    # Freeze snapshot: the unit's recorded state is unchanged by the late review.
    sub.refresh_from_db()
    assert sub.status == SubmissionStatus.ACCEPTED
    assert sub.review_count == snap_count
    assert sub.review_answer_tallies == snap_tally
    # And the donor is not re-settled by a post-decision review.
    donor.refresh_from_db()
    assert donor.audio_points == donor_points


def test_late_review_after_reject_still_credits_reviewer():
    donor = _user("donor")
    sub = _audio(owner=donor, words=20)
    for i in range(4):
        _review(sub, _user(f"r{i}"), macedonian=False)  # rejected (unreachable)
    sub.refresh_from_db()
    assert sub.status == SubmissionStatus.REJECTED
    snap_count = sub.review_count

    late = _user("late")
    res = _review(sub, late)
    assert res["already_decided"] is True
    assert res["donation_status"] == SubmissionStatus.REJECTED
    assert res["awarded_points"] == 7  # award is independent of the reject
    late.refresh_from_db()
    assert late.review_points == 7
    sub.refresh_from_db()
    assert sub.review_count == snap_count  # frozen, not incremented
    donor.refresh_from_db()
    assert donor.audio_points == 0  # donor stays revoked; late review can't flip


def test_late_review_on_accepted_raw_text_doc_credits_without_rollup_change():
    donor = _user("donor")
    donation, files = _raw_text(owner=donor, n_files=2, pages=2)  # each intrinsic 20
    doc, sibling = files
    for i in range(7):
        _review(doc, _user(f"r{i}"), donation_type=DonationReviewType.RAW_TEXT)
    doc.refresh_from_db()
    assert doc.status == SubmissionStatus.ACCEPTED
    snap_count = doc.review_count

    late = _user("late")
    res = _review(doc, late, donation_type=DonationReviewType.RAW_TEXT)
    assert res["already_decided"] is True
    assert res["awarded_points"] == 7  # round(0.35 * 20)
    late.refresh_from_db()
    assert late.review_points == 7
    doc.refresh_from_db()
    sibling.refresh_from_db()
    donation.refresh_from_db()
    assert doc.status == SubmissionStatus.ACCEPTED
    assert doc.review_count == snap_count          # file snapshot frozen
    assert sibling.status == SubmissionStatus.PENDING
    assert donation.status == SubmissionStatus.PENDING  # rollup unaffected


def test_tally_matches_recompute_from_answers():
    """The denormalized tally must equal a recompute over the stored answers.
    (Holds while the unit is open; once terminal the tally is frozen as the
    decision snapshot - see the late-review tests.)"""
    sub = _audio(owner=_user("donor"), words=20)
    for i in range(5):  # alternate good_quality; stays PENDING
        _review(sub, _user(f"r{i}"), good_quality=(i % 2 == 0))
    sub.refresh_from_db()
    assert sub.status == SubmissionStatus.PENDING

    preferred = REVIEW_QUESTIONS["audio"]
    recompute = {}
    for rev in DonationReview.objects.filter(donation_type="audio", donation_id=sub.id):
        for qid, pref in preferred.items():
            if rev.answers[qid] == pref:
                recompute[qid] = recompute.get(qid, 0) + 1
    assert sub.review_answer_tallies == recompute


# --- scheduler --------------------------------------------------------------

def test_scheduler_prioritizes_more_reviewed():
    a = _user("a")
    b = _user("b")
    fresh = _audio(owner=a, words=20)
    fresh.review_count = 0
    fresh.save(update_fields=["review_count"])
    almost = _audio(owner=a, words=20)
    almost.review_count = 5
    almost.save(update_fields=["review_count"])

    res = _client(b).get("/api/review/next/?type=audio", secure=True)
    assert res.data["donation"]["donation_id"] == str(almost.id)


# --- review-scoped media gating ---------------------------------------------

def test_review_media_guard():
    a = _user("a")
    b = _user("b")
    sub = _audio(owner=a)
    # Owner cannot use the review media path.
    owner_res = _client(a).get(f"/api/review/audio/{sub.id}/file/", secure=True)
    assert owner_res.status_code == 403
    # Eligible reviewer passes the guard (404 only because no real file on disk).
    rev_res = _client(b).get(f"/api/review/audio/{sub.id}/file/", secure=True)
    assert rev_res.status_code == 404


# --- raw-text per-document review -------------------------------------------

def test_raw_text_review_award_is_per_document():
    a = _user("a")
    b = _user("b")
    donation, files = _raw_text(owner=a, n_files=1, pages=2)  # one doc, intrinsic 20
    res = _client(b).post(
        "/api/review/",
        {
            "donation_type": "raw_text",
            "donation_id": str(donation.id),
            "file_id": files[0].id,
            "answers": _answers("raw_text"),
        },
        format="json", secure=True,
    )
    assert res.status_code == 201
    assert res.data["awarded_points"] == 7  # round(0.35 * 20)


def test_raw_text_next_returns_one_document():
    _raw_text(owner=_user("a"), n_files=3)
    res = _client(_user("b")).get("/api/review/next/?type=raw_text", secure=True)
    d = res.data["donation"]
    assert d is not None
    assert "file_id" in d and "file" in d  # one document, not a `files` array
    assert "files" not in d


def test_raw_text_accept_one_document_leaves_siblings():
    donor = _user("donor")
    donation, files = _raw_text(owner=donor, n_files=2)
    doc, sibling = files
    for i in range(7):
        _review(doc, _user(f"r{i}"), donation_type=DonationReviewType.RAW_TEXT)
    doc.refresh_from_db()
    sibling.refresh_from_db()
    donation.refresh_from_db()
    assert doc.status == SubmissionStatus.ACCEPTED
    assert sibling.status == SubmissionStatus.PENDING
    assert donation.status == SubmissionStatus.PENDING  # rollup: not all decided


def test_raw_text_reject_one_document_leaves_siblings():
    donation, files = _raw_text(owner=_user("donor"), n_files=2)
    doc, sibling = files
    for i in range(4):  # macedonian unreachable after the 4th non-preferred
        _review(doc, _user(f"r{i}"), donation_type=DonationReviewType.RAW_TEXT, macedonian=False)
    doc.refresh_from_db()
    sibling.refresh_from_db()
    assert doc.status == SubmissionStatus.REJECTED
    assert sibling.status == SubmissionStatus.PENDING


def test_raw_text_donation_rollup_and_per_file_points():
    donor = _user("donor")
    donation, files = _raw_text(owner=donor, n_files=2, pages=2)  # 20 pts each
    accepted, rejected = files
    # Accept the first document.
    for i in range(7):
        _review(accepted, _user(f"a{i}"), donation_type=DonationReviewType.RAW_TEXT)
    # Reject the second.
    for i in range(4):
        _review(rejected, _user(f"r{i}"), donation_type=DonationReviewType.RAW_TEXT, macedonian=False)

    donation.refresh_from_db()
    # Mixed outcomes → donation rollup is neither fully accepted nor rejected.
    assert donation.status == SubmissionStatus.PENDING
    # Donor is credited only for the accepted document (the rejected one scores 0).
    assert donation.awarded_points == 20
    donor.refresh_from_db()
    assert donor.raw_text_points == 20


def test_raw_text_rollup_all_accepted():
    donation, files = _raw_text(owner=_user("donor"), n_files=2)
    for doc in files:
        for i in range(7):
            _review(doc, _user(f"u{doc.id}_{i}"), donation_type=DonationReviewType.RAW_TEXT)
    donation.refresh_from_db()
    assert donation.status == SubmissionStatus.ACCEPTED


def test_raw_text_cannot_review_same_document_twice_but_siblings_ok():
    donation, files = _raw_text(owner=_user("a"), n_files=2)
    doc, sibling = files
    reviewer = _user("b")
    _review(doc, reviewer, donation_type=DonationReviewType.RAW_TEXT)
    # Same document again → duplicate.
    with pytest.raises(Exception):
        _review(doc, reviewer, donation_type=DonationReviewType.RAW_TEXT)
    # A sibling document by the same reviewer is allowed.
    res = _review(sibling, reviewer, donation_type=DonationReviewType.RAW_TEXT)
    assert res["review_id"]


def test_word_documents_hidden_from_review():
    donor = _user("donor")
    donation = RawTextDonation.objects.create(owner=donor, status=SubmissionStatus.PENDING)
    pdf = RawTextDonationFile.objects.create(
        donation=donation, file="raw_text_donations/x.pdf", original_filename="x.pdf",
        mime_type="application/pdf", size_bytes=100, page_count=1, position=0,
    )
    docx = RawTextDonationFile.objects.create(
        donation=donation, file="raw_text_donations/y.docx", original_filename="y.docx",
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        size_bytes=100, page_count=1, position=1,
    )
    reviewer = _user("b")
    # The scheduler only ever surfaces the PDF, never the Word doc.
    res = _client(reviewer).get("/api/review/next/?type=raw_text", secure=True)
    assert res.data["donation"]["file_id"] == pdf.id
    # A direct submit against the Word doc is refused.
    out = _client(reviewer).post(
        "/api/review/",
        {"donation_type": "raw_text", "donation_id": str(donation.id),
         "file_id": docx.id, "answers": _answers("raw_text")},
        format="json", secure=True,
    )
    assert out.status_code == 409 and out.data["code"] == "not_reviewable"
    # And the review media path won't serve it.
    media = _client(reviewer).get(
        f"/api/review/raw-text/{donation.id}/files/{docx.id}/", secure=True
    )
    assert media.status_code == 403


def test_raw_text_media_guard_is_per_document():
    a = _user("a")
    b = _user("b")
    donation, files = _raw_text(owner=a, n_files=2)
    doc, sibling = files
    # Finalize `doc` (reject it).
    for i in range(4):
        _review(doc, _user(f"r{i}"), donation_type=DonationReviewType.RAW_TEXT, macedonian=False)
    # A finalized document is closed for review media...
    closed = _client(b).get(f"/api/review/raw-text/{donation.id}/files/{doc.id}/", secure=True)
    assert closed.status_code == 403
    # ...while a still-pending sibling passes the guard (404 only: no file on disk).
    open_sib = _client(b).get(f"/api/review/raw-text/{donation.id}/files/{sibling.id}/", secure=True)
    assert open_sib.status_code == 404
