"""Community donation review: eligibility, the backlog-clearing scheduler, and
the atomic submit/finalize. The decision is derived per-question from the
questionnaire answers - each question is a category tallied across a review
unit's up-to-10 reviews; all categories must reach CATEGORY_PASS to accept, and
any category that can no longer reach it rejects.

The review UNIT differs by type, absorbed behind ``ReviewSubject``:
- audio / handwritten - the whole submission (reviewed_file is NULL).
- raw_text - a single document (RawTextDonationFile); the parent RawTextDonation
  is the batch and its status is a rollup of its files.

See models.DonationReview and review_questions.py."""

from django.db import transaction

from .choices import DonationReviewType, SubmissionStatus
from .leaderboard_points import (
    compute_review_award,
    recalculate_user_points,
    sync_audio_submission_points,
    sync_handwritten_submission_points,
    sync_raw_text_donation_points,
)
from .models import (
    AudioSubmission,
    DonationReview,
    HandwrittenSubmission,
    RawTextDonation,
    RawTextDonationFile,
)
from .review_questions import (
    CATEGORY_PASS,
    MAX_REVIEWS,
    preferred_for,
    required_question_ids_for_unit,
)
from .throttles import hash_client_ip
from .upload_limits import exclude_word_documents, raw_text_filename_is_word


class ReviewError(Exception):
    """Carries an HTTP status + machine code for the view layer."""

    def __init__(self, message, *, status_code=409, code=None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


# --- review-subject adapter --------------------------------------------------
# One generic engine drives every type. The subject wraps the underlying review
# unit and resolves ownership / review-state / points so the engine never has to
# branch on type.

class ReviewSubject:
    donation_type = None      # DonationReviewType value
    queryset_model = None     # model whose rows are review units
    order_fields = ("-review_count", "created_at")
    touch_updated_at = True   # whether the unit row has an auto_now updated_at

    def __init__(self, obj):
        self.obj = obj

    # construction -----------------------------------------------------------
    @classmethod
    def eligible_qs(cls, user, reviewer_ip_hash):
        raise NotImplementedError

    @classmethod
    def lock_and_load(cls, unit_id):
        raise NotImplementedError

    # identity ---------------------------------------------------------------
    @property
    def review_unit_id(self):
        return self.obj.pk

    @property
    def donation_id(self):
        return self.obj.pk          # parent UUID; overridden for raw_text

    @property
    def unit_created_at(self):
        """When this review unit was created - drives the informational-question
        cutoff. Audio/handwritten submissions carry created_at directly; raw_text
        reads it from the parent donation (the file row has none)."""
        return self.obj.created_at

    reviewed_file = None            # overridden for raw_text

    # ownership (resolved from the parent for raw_text) ----------------------
    @property
    def owner_id(self):
        return self.obj.owner_id

    @property
    def owner_ip_hash(self):
        return getattr(self.obj, "owner_ip_hash", None)

    # review state lives on the unit row ------------------------------------
    @property
    def status(self):
        return self.obj.status

    @status.setter
    def status(self, value):
        self.obj.status = value

    @property
    def review_count(self):
        return self.obj.review_count

    @review_count.setter
    def review_count(self, value):
        self.obj.review_count = value

    @property
    def review_answer_tallies(self):
        return self.obj.review_answer_tallies

    @review_answer_tallies.setter
    def review_answer_tallies(self, value):
        self.obj.review_answer_tallies = value

    def persist_unit(self, update_fields):
        if self.touch_updated_at:
            update_fields = [*update_fields, "updated_at"]
        self.obj.save(update_fields=update_fields)

    def already_reviewed_exists(self, user):
        raise NotImplementedError

    def compute_award(self):
        return compute_review_award(self.donation_type, self.obj)

    def is_reviewable(self):
        """Whether this unit may be surfaced/submitted for review at all (beyond
        the status/ownership guards). Default yes; raw_text hides Word docs."""
        return True

    def sync_points(self):
        raise NotImplementedError


class SubmissionSubject(ReviewSubject):
    """Audio / handwritten: the submission row is both the unit and the owner."""

    @classmethod
    def eligible_qs(cls, user, reviewer_ip_hash):
        qs = cls.queryset_model.objects.filter(
            status=SubmissionStatus.PENDING,
            review_count__lt=MAX_REVIEWS,
        ).exclude(owner_id=user.id)
        reviewed_ids = DonationReview.objects.filter(
            donation_type=cls.donation_type,
            reviewer=user,
            reviewed_file__isnull=True,
        ).values_list("donation_id", flat=True)
        qs = qs.exclude(id__in=reviewed_ids)
        if reviewer_ip_hash:
            qs = qs.exclude(owner_ip_hash=reviewer_ip_hash)
        return qs

    @classmethod
    def lock_and_load(cls, unit_id):
        row = cls.queryset_model.objects.select_for_update().filter(pk=unit_id).first()
        return cls(row) if row is not None else None

    def already_reviewed_exists(self, user):
        return DonationReview.objects.filter(
            donation_type=self.donation_type,
            donation_id=self.donation_id,
            reviewed_file__isnull=True,
            reviewer=user,
        ).exists()

    def sync_points(self):
        _SYNC_BY_TYPE[self.donation_type](self.obj)


class AudioSubject(SubmissionSubject):
    donation_type = DonationReviewType.AUDIO
    queryset_model = AudioSubmission


class HandwrittenSubject(SubmissionSubject):
    donation_type = DonationReviewType.HANDWRITTEN
    queryset_model = HandwrittenSubmission


class RawTextFileSubject(ReviewSubject):
    """raw_text: the unit is one RawTextDonationFile; ownership lives on the
    parent RawTextDonation, whose status is a rollup of its files."""

    donation_type = DonationReviewType.RAW_TEXT
    queryset_model = RawTextDonationFile
    order_fields = ("-review_count", "donation__created_at", "id")
    touch_updated_at = False   # RawTextDonationFile has no updated_at

    @property
    def donation_id(self):
        return self.obj.donation_id

    @property
    def reviewed_file(self):
        return self.obj

    @property
    def unit_created_at(self):
        return self.obj.donation.created_at

    @property
    def owner_id(self):
        return self.obj.donation.owner_id

    @property
    def owner_ip_hash(self):
        return self.obj.donation.owner_ip_hash

    @classmethod
    def eligible_qs(cls, user, reviewer_ip_hash):
        qs = (
            RawTextDonationFile.objects.select_related("donation")
            .filter(status=SubmissionStatus.PENDING, review_count__lt=MAX_REVIEWS)
            .exclude(donation__owner_id=user.id)
        )
        # Word docs can't be rendered inline yet - keep them out of review.
        qs = exclude_word_documents(qs)
        reviewed_file_ids = DonationReview.objects.filter(
            donation_type=cls.donation_type,
            reviewer=user,
            reviewed_file__isnull=False,
        ).values_list("reviewed_file_id", flat=True)
        qs = qs.exclude(id__in=reviewed_file_ids)
        if reviewer_ip_hash:
            qs = qs.exclude(donation__owner_ip_hash=reviewer_ip_hash)
        return qs

    @classmethod
    def lock_and_load(cls, unit_id):
        # Lock only the FILE row (of=self) so sibling files of the same donation
        # can be reviewed concurrently; the parent is locked later in sync_points.
        row = (
            RawTextDonationFile.objects.select_for_update(of=("self",))
            .select_related("donation")
            .filter(pk=unit_id)
            .first()
        )
        return cls(row) if row is not None else None

    def already_reviewed_exists(self, user):
        return DonationReview.objects.filter(
            donation_type=self.donation_type,
            reviewed_file=self.obj,
            reviewer=user,
        ).exists()

    def is_reviewable(self):
        return not raw_text_filename_is_word(self.obj.original_filename)

    def sync_points(self):
        # Lock the parent (file already locked) before the rollup recompute to
        # serialize concurrent finalizes of different files of one donation.
        parent = RawTextDonation.objects.select_for_update().get(pk=self.donation_id)
        sync_raw_text_donation_points(parent)


_SUBJECT_BY_TYPE = {
    DonationReviewType.AUDIO: AudioSubject,
    DonationReviewType.HANDWRITTEN: HandwrittenSubject,
    DonationReviewType.RAW_TEXT: RawTextFileSubject,
}
_SYNC_BY_TYPE = {
    DonationReviewType.AUDIO: sync_audio_submission_points,
    DonationReviewType.HANDWRITTEN: sync_handwritten_submission_points,
    DonationReviewType.RAW_TEXT: sync_raw_text_donation_points,
}


def subject_class_for(donation_type: str):
    cls = _SUBJECT_BY_TYPE.get(donation_type)
    if cls is None:
        raise ReviewError(
            f"Unknown donation type '{donation_type}'.", status_code=400, code="bad_type"
        )
    return cls


# --- request helpers ---------------------------------------------------------

def get_client_ip(request) -> str:
    """Last hop of X-Forwarded-For (nginx appends the real client), else
    REMOTE_ADDR. Mirrors views_check_scanned._get_client_ip."""
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        return xff.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "") or ""


def reviewer_ip_hash_from_request(request) -> str | None:
    ip = get_client_ip(request)
    return hash_client_ip(ip) if ip else None


# --- scheduler + view guard --------------------------------------------------

def next_for_review(donation_type: str, user, reviewer_ip_hash: str | None):
    """The scheduler: surface review units that already have the MOST reviews
    first, so near-complete ones clear the backlog before fresh ones start."""
    Subject = subject_class_for(donation_type)
    row = (
        Subject.eligible_qs(user, reviewer_ip_hash)
        .order_by(*Subject.order_fields)
        .first()
    )
    return Subject(row) if row is not None else None


def can_review_view(user, reviewer_ip_hash, *, status, owner_id, owner_ip_hash) -> bool:
    """Whether `user` may VIEW a review unit's media. Looser than eligible_qs
    (allows already-reviewed, so media stays viewable while submitting) but still
    blocks owner + same-IP + finalized units. For raw_text pass the FILE's status
    (a finalized document is closed even while its donation is still pending)."""
    if status != SubmissionStatus.PENDING:
        return False
    if owner_id is not None and owner_id == user.id:
        return False
    if reviewer_ip_hash and owner_ip_hash and owner_ip_hash == reviewer_ip_hash:
        return False
    return True


# --- answer validation + submit ---------------------------------------------

def validate_answers(donation_type: str, answers, *, created_at=None) -> dict:
    """Ensure `answers` carries exactly this unit's question ids, all booleans.
    The required set depends on the unit's `created_at` (cutoff-gated
    informational questions; see review_questions.required_question_ids_for_unit).
    Returns the validated dict. Raises ReviewError(400) otherwise."""
    if not isinstance(answers, dict):
        raise ReviewError(
            "`answers` must be an object.", status_code=400, code="bad_answers"
        )
    required = required_question_ids_for_unit(donation_type, created_at)
    if set(answers) != required:
        raise ReviewError(
            "`answers` must answer exactly the questions for this donation type.",
            status_code=400,
            code="bad_answers_keys",
        )
    # isinstance(True, int) is True, so check bool explicitly to reject 1/0/"yes".
    if any(not isinstance(v, bool) for v in answers.values()):
        raise ReviewError(
            "Every answer must be true or false.",
            status_code=400,
            code="bad_answer_value",
        )
    return answers


def submit_review(
    *, donation_type: str, review_unit_id, user, reviewer_ip_hash: str | None,
    answers: dict,
):
    """Record a review and credit the reviewer 35% instantly; while the unit is
    still open, tally the preferred answers per question and finalize it once the
    per-category thresholds decide it. Atomic + row-locked against concurrent
    reviews of the same unit. `review_unit_id` is the submission id
    (audio/handwritten) or the RawTextDonationFile id (raw_text).

    No reservation: concurrent reviewers may all land on the same near-terminal
    unit. Rather than reject the losers, a valid distinct review is ALWAYS
    recorded and credited (the award is outcome-independent). The decision is a
    write-once-terminal reduction - once the unit is ACCEPTED/REJECTED its status,
    count, and tallies are frozen (the decision snapshot); late reviews still
    earn points but don't mutate the unit or re-settle the donor. `decision_open`
    drives that split."""
    Subject = subject_class_for(donation_type)

    with transaction.atomic():
        subject = Subject.lock_and_load(review_unit_id)
        if subject is None:
            raise ReviewError("Not found.", status_code=404, code="not_found")
        if not subject.is_reviewable():
            raise ReviewError(
                "This document type is not available for review yet.",
                status_code=409,
                code="not_reviewable",
            )
        if subject.owner_id is not None and subject.owner_id == user.id:
            raise ReviewError(
                "You cannot review your own donation.",
                status_code=403,
                code="own_donation",
            )
        owner_hash = subject.owner_ip_hash
        if reviewer_ip_hash and owner_hash and owner_hash == reviewer_ip_hash:
            raise ReviewError(
                "You cannot review a donation from your own network.",
                status_code=403,
                code="same_ip",
            )
        if subject.already_reviewed_exists(user):
            raise ReviewError(
                "You have already reviewed this document.",
                status_code=409,
                code="duplicate",
            )

        # Validate against THIS unit's question set (cutoff-gated informational
        # questions need the unit's created_at, available only after load).
        answers = validate_answers(
            donation_type, answers, created_at=subject.unit_created_at
        )

        # PENDING ⇒ this review still feeds the decision; terminal ⇒ the unit is
        # already decided and frozen, so we only record + credit (a late review).
        # (A PENDING unit always has review_count < MAX_REVIEWS - n=10 is always
        # terminal in the same submit - so the old `full` guard folds into this.)
        decision_open = subject.status == SubmissionStatus.PENDING

        award = subject.compute_award()
        review = DonationReview.objects.create(
            donation_type=donation_type,
            donation_id=subject.donation_id,
            reviewed_file=subject.reviewed_file,
            reviewer=user,
            reviewer_ip_hash=reviewer_ip_hash,
            answers=answers,
            awarded_points=award,
        )

        if decision_open:
            subject.review_count = subject.review_count + 1
            n = subject.review_count
            preferred = preferred_for(donation_type)
            tally = subject.review_answer_tallies or {}
            for qid, pref in preferred.items():
                if answers[qid] == pref:
                    tally[qid] = tally.get(qid, 0) + 1
            subject.review_answer_tallies = tally

            # A category passes at CATEGORY_PASS preferred answers; it's
            # unreachable once it can't get there within the remaining reviews.
            # Reject (any category unreachable) takes precedence over accept (all
            # categories passed) - they're mutually exclusive in practice.
            def passes(c):
                return tally.get(c, 0) >= CATEGORY_PASS

            def unreachable(c):
                return tally.get(c, 0) + (MAX_REVIEWS - n) < CATEGORY_PASS

            update_fields = ["review_count", "review_answer_tallies"]
            terminal = False
            if any(unreachable(c) for c in preferred):
                subject.status = SubmissionStatus.REJECTED
                terminal = True
            elif all(passes(c) for c in preferred):
                subject.status = SubmissionStatus.ACCEPTED
                terminal = True
            if terminal:
                update_fields.append("status")
            subject.persist_unit(update_fields)

            # On a terminal decision, re-sync the donor's points (REJECTED revokes
            # the instant credit; for raw_text this also rolls up the donation).
            if terminal:
                subject.sync_points()

        # Credit the reviewer instantly (independent of the unit outcome, and
        # whether or not the unit was still open).
        recalculate_user_points(user.id)

    return {
        "review_id": str(review.id),
        "awarded_points": award,
        "donation_status": subject.status,
        "already_decided": not decision_open,
    }
