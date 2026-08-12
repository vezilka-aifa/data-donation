from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.utils import timezone

from .choices import (
    OCRSubmissionStatus,
    PublicDonationStatus,
    ScannedTextCheckStatus,
    SubmissionStatus,
)
from .choices import DonationReviewType
from .models import (
    AudioSubmission,
    DonationReview,
    HandwrittenSubmission,
    OCRSubmission,
    PublicDonation,
    RawTextDonation,
    ScannedTextCheck,
)


def count_words_from_text(text: str | None) -> int:
    if not isinstance(text, str):
        return 0
    normalized = text.strip()
    if not normalized:
        return 0
    return len(normalized.split())


# Per-word weighting for handwritten + audio submissions. The FE
# (`reading-text-utils.calcPoints`) mirrors this multiplier; keep both in
# sync whenever the weighting changes. OCR scores per page (see
# OCR_POINTS_PER_PAGE below) - different effort profile.
HANDWRITTEN_POINTS_PER_WORD = 1
AUDIO_POINTS_PER_WORD = 1


# --- intrinsic (owner-agnostic) point value ---------------------------------
# The "worth" of a donation independent of who submitted it or its status.
# Used to reward community reviewers (35% of intrinsic) even when the donor is
# anonymous or the donation is rejected - the reviewer did the work either way.
# The owner-credit `compute_*` functions below gate this on owner/status.


def handwritten_intrinsic_points(submission: HandwrittenSubmission) -> int:
    return (
        count_words_from_text(submission.digital_text) * HANDWRITTEN_POINTS_PER_WORD
        + source_text_file_points(submission)
    )


def audio_intrinsic_points(submission: AudioSubmission) -> int:
    return (
        count_words_from_text(submission.digital_text) * AUDIO_POINTS_PER_WORD
        + source_text_file_points(submission)
    )


def compute_handwritten_points(submission: HandwrittenSubmission) -> int:
    # Credited instantly on submit (PENDING) and revoked only if an admin
    # later REJECTS - so PENDING and ACCEPTED both score, REJECTED scores 0.
    if submission.owner_id is None:
        return 0
    if submission.status == SubmissionStatus.REJECTED:
        return 0
    return handwritten_intrinsic_points(submission)


def compute_audio_points(submission: AudioSubmission) -> int:
    # See compute_handwritten_points - instant credit, revoked on reject.
    if submission.owner_id is None:
        return 0
    if submission.status == SubmissionStatus.REJECTED:
        return 0
    return audio_intrinsic_points(submission)


# OCR upload+correct rewards per uploaded page - deliberately higher than the
# correct-only scanned-text check (1 pt/page, SCANNED_TEXT_POINTS_PER_PAGE)
# because the donor both uploads the document and proofreads it. page_count is
# set at upload from the real document page count (tasks.py / views_ocr.py).
OCR_POINTS_PER_PAGE = 10


def compute_ocr_points(submission: OCRSubmission) -> int:
    if submission.owner_id is None:
        return 0
    if submission.status != OCRSubmissionStatus.COMPLETED:
        return 0
    return (submission.page_count or 0) * OCR_POINTS_PER_PAGE


# Raw-text drag-and-drop donations. Type-aware: a flat rate per image,
# and a per-page rate for documents (PDF page counts are exact; Word
# counts are a cheap estimate - see
# upload_limits.compute_raw_text_file_page_count, computed at upload and
# stored on RawTextDonationFile.page_count).
RAW_TEXT_POINTS_PER_IMAGE = 10
RAW_TEXT_POINTS_PER_PAGE = 10
_RAW_TEXT_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".tiff", ".tif")


def _raw_text_file_is_image(file) -> bool:
    mime = (file.mime_type or "").lower()
    if mime.startswith("image/"):
        return True
    return (file.original_filename or "").lower().endswith(_RAW_TEXT_IMAGE_EXTS)


def raw_text_file_intrinsic_points(file) -> int:
    """Owner-agnostic value of ONE document: 10 for an image, 10 per page for a
    document. page_count is precomputed at upload and stored on the file."""
    if _raw_text_file_is_image(file):
        return RAW_TEXT_POINTS_PER_IMAGE
    return (file.page_count or 1) * RAW_TEXT_POINTS_PER_PAGE


def source_text_file_points(submission) -> int:
    """Reward for a self-uploaded source file (audio/handwriting self-text mode),
    using the same rates as raw-text bulk donations: flat per image, per page for
    documents. `source_text_file_page_count` is the probe's page count (None for
    images, which the donor self-sourced as a single image); 0 when there's no
    source file."""
    if not getattr(submission, "source_text_file", None):
        return 0
    page_count = submission.source_text_file_page_count
    if page_count is None:  # image - PDFs always carry a probed page count
        return RAW_TEXT_POINTS_PER_IMAGE
    return (page_count or 1) * RAW_TEXT_POINTS_PER_PAGE


def raw_text_intrinsic_points(donation: RawTextDonation) -> int:
    """Owner-agnostic value of the whole donation - pure sum over its files."""
    return sum(raw_text_file_intrinsic_points(f) for f in donation.files.all())


def compute_raw_text_points(donation: RawTextDonation) -> int:
    """Per-document: each file is credited instantly at PENDING and stays
    credited if ACCEPTED; a REJECTED file scores 0. So a donation's award is the
    sum over its non-rejected files (community review now decides per document)."""
    if donation.owner_id is None:
        return 0
    return sum(
        raw_text_file_intrinsic_points(f)
        for f in donation.files.all()
        if f.status != SubmissionStatus.REJECTED
    )


def recompute_raw_text_rollup(donation: RawTextDonation) -> None:
    """Derive the donation's status from its documents: ACCEPTED iff every file
    is accepted, REJECTED iff every file is rejected, else PENDING. Caller is
    responsible for locking the parent row (see sync_raw_text_donation_points)."""
    statuses = set(donation.files.values_list("status", flat=True))
    if statuses == {SubmissionStatus.ACCEPTED}:
        new_status = SubmissionStatus.ACCEPTED
    elif statuses == {SubmissionStatus.REJECTED}:
        new_status = SubmissionStatus.REJECTED
    else:
        new_status = SubmissionStatus.PENDING
    if donation.status != new_status:
        donation.status = new_status
        donation.save(update_fields=["status", "updated_at"])


# --- community-review reward -------------------------------------------------
# A reviewer earns this fraction of a donation's intrinsic value per review,
# credited instantly regardless of the eventual majority-wins outcome.
REVIEW_AWARD_FRACTION = 0.35


def intrinsic_points_value(donation_type: str, unit) -> int:
    """Intrinsic value of one review UNIT: the submission for audio/handwritten,
    a single RawTextDonationFile (one document) for raw_text."""
    if donation_type == DonationReviewType.AUDIO:
        return audio_intrinsic_points(unit)
    if donation_type == DonationReviewType.HANDWRITTEN:
        return handwritten_intrinsic_points(unit)
    if donation_type == DonationReviewType.RAW_TEXT:
        return raw_text_file_intrinsic_points(unit)
    return 0


def compute_review_award(donation_type: str, unit) -> int:
    return round(intrinsic_points_value(donation_type, unit) * REVIEW_AWARD_FRACTION)


def compute_scanned_text_check_points(check: ScannedTextCheck) -> int:
    """Awarded on submit. 1 point per checked page by default -
    tuneable via SCANNED_TEXT_POINTS_PER_PAGE. Quality is currently
    bounded only by the fixed batch size (SCANNED_TEXT_PAGES_PER_CLAIM);
    a future "Check donated content" voting layer can introduce peer
    review of checks themselves and clawback points on rejection."""
    if check.owner_id is None:
        return 0
    if check.status != ScannedTextCheckStatus.SUBMITTED:
        return 0
    pages = check.claimed_page_indices or []
    return len(pages) * int(settings.SCANNED_TEXT_POINTS_PER_PAGE)


# --- public donation API reward (only logged-in owners earn) -----------------
# Flat per accepted item: crawled text can be arbitrarily long, so a flat rate
# avoids "donate one huge article for a fortune". Bounded by a per-user daily
# cap so an auto-donating browser extension can't dominate the leaderboard -
# 20 points per page against a 400/day cap means the first 20 pages earn, which
# is about one active reading hour at the extension's own 20/hour throttle.
# Agent (API-key) donations always score 0 (owner_id is None), which is also
# what keeps the key-only media endpoints from being a points faucet.


def public_donation_intrinsic_points(donation) -> int:
    return int(settings.PUBLIC_DONATION_POINTS_PER_ITEM)


def _public_points_awarded_today(owner_id, exclude_id=None) -> int:
    if owner_id is None:
        return 0
    start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    qs = PublicDonation.objects.filter(owner_id=owner_id, created_at__gte=start)
    if exclude_id is not None:
        qs = qs.exclude(pk=exclude_id)
    return qs.aggregate(total=Sum("awarded_points"))["total"] or 0


def compute_public_donation_points(donation) -> int:
    # Instant credit on ACCEPTED for a signed-in owner, bounded by the remaining
    # daily cap; anonymous/crawler and non-accepted score 0.
    if donation.owner_id is None:
        return 0
    if donation.status != PublicDonationStatus.ACCEPTED:
        return 0
    cap = int(settings.PUBLIC_DONATION_DAILY_POINT_CAP)
    already = _public_points_awarded_today(donation.owner_id, exclude_id=donation.id)
    remaining = max(0, cap - already)
    return min(public_donation_intrinsic_points(donation), remaining)


def sync_public_donation_points(donation, previous_owner_id=None) -> None:
    _sync_submission_points(
        donation,
        compute_public_donation_points(donation),
        previous_owner_id=previous_owner_id,
    )


def recalculate_user_points(user_id) -> None:
    User = get_user_model()

    handwritten_points = (
        HandwrittenSubmission.objects.filter(owner_id=user_id).aggregate(
            total=Sum("awarded_points")
        )["total"]
        or 0
    )
    audio_points = (
        AudioSubmission.objects.filter(owner_id=user_id).aggregate(
            total=Sum("awarded_points")
        )["total"]
        or 0
    )
    ocr_points = (
        OCRSubmission.objects.filter(owner_id=user_id).aggregate(
            total=Sum("awarded_points")
        )["total"]
        or 0
    )
    scanned_text_points = (
        ScannedTextCheck.objects.filter(owner_id=user_id).aggregate(
            total=Sum("awarded_points")
        )["total"]
        or 0
    )
    raw_text_points = (
        RawTextDonation.objects.filter(owner_id=user_id).aggregate(
            total=Sum("awarded_points")
        )["total"]
        or 0
    )
    review_points = (
        DonationReview.objects.filter(reviewer_id=user_id).aggregate(
            total=Sum("awarded_points")
        )["total"]
        or 0
    )
    public_donation_points = (
        PublicDonation.objects.filter(owner_id=user_id).aggregate(
            total=Sum("awarded_points")
        )["total"]
        or 0
    )
    total_points = (
        handwritten_points
        + audio_points
        + ocr_points
        + scanned_text_points
        + raw_text_points
        + review_points
        + public_donation_points
    )

    User.objects.filter(pk=user_id).update(
        handwritten_points=handwritten_points,
        audio_points=audio_points,
        ocr_points=ocr_points,
        scanned_text_points=scanned_text_points,
        raw_text_points=raw_text_points,
        review_points=review_points,
        public_donation_points=public_donation_points,
        total_points=total_points,
        leaderboard_points=float(total_points),
    )


def _sync_submission_points(
    submission,
    target_points: int,
    previous_owner_id=None,
) -> None:
    previous_points = submission.awarded_points or 0
    owner_changed = (
        previous_owner_id is not None and previous_owner_id != submission.owner_id
    )

    if previous_points == target_points and not owner_changed:
        return

    submission.awarded_points = target_points
    submission.save(update_fields=["awarded_points"])

    if owner_changed:
        recalculate_user_points(previous_owner_id)

    if submission.owner_id is not None:
        recalculate_user_points(submission.owner_id)


def sync_handwritten_submission_points(
    submission: HandwrittenSubmission,
    previous_owner_id=None,
) -> None:
    _sync_submission_points(
        submission,
        compute_handwritten_points(submission),
        previous_owner_id=previous_owner_id,
    )


def sync_audio_submission_points(submission: AudioSubmission, previous_owner_id=None) -> None:
    _sync_submission_points(
        submission,
        compute_audio_points(submission),
        previous_owner_id=previous_owner_id,
    )


def sync_ocr_submission_points(submission: OCRSubmission, previous_owner_id=None) -> None:
    _sync_submission_points(
        submission,
        compute_ocr_points(submission),
        previous_owner_id=previous_owner_id,
    )


def sync_scanned_text_check_points(
    check: ScannedTextCheck, previous_owner_id=None
) -> None:
    _sync_submission_points(
        check,
        compute_scanned_text_check_points(check),
        previous_owner_id=previous_owner_id,
    )


def sync_raw_text_donation_points(
    donation: RawTextDonation, previous_owner_id=None
) -> None:
    # Re-derive the donation's rollup status from its files first, then credit
    # the donor for the non-rejected documents. Callers that mutate file status
    # concurrently (the review engine) must lock the parent row before calling.
    recompute_raw_text_rollup(donation)
    _sync_submission_points(
        donation,
        compute_raw_text_points(donation),
        previous_owner_id=previous_owner_id,
    )
