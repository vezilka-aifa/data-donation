import hashlib
import random
import secrets
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.utils import timezone

from .choices import (
    Dialect,
    DonationModality,
    DonationReviewType,
    HandwrittenTextOrigin,
    PublicContentType,
    PublicDonationStatus,
    SubmissionStatus,
    TextAvailabilityStatus,
    OCRSubmissionStatus,
    OcrServiceJobStatus,
    ScannedTextCheckStatus,
    ScannedTextDocumentStatus,
)


class AvailableTextManager(models.Manager):
    """Picker lives on the manager - the query is stateless and has no
    business in `text_lifecycle.py` (which is about reservations, locks
    and retirement; all dormant after the multi-donate refactor).
    """

    def pick_random(self, *, modality=None):
        """Return one random AvailableText, or raise NoAvailableTextError.

        `modality` is currently ignored; reserved for future
        load-balancing (e.g. least-donated-first).

        #91 - algorithm switched from `order_by("?")` (which compiles
        to `ORDER BY RANDOM()` - Postgres materialises every AVAILABLE
        row, sorts the entire set by a random key, then returns LIMIT 1
        - full sequential scan per call) to a count + random-offset
        pair. Two indexed queries instead of one O(N log N) sort; cost
        is constant as the AvailableText pool grows past 50k rows.
        The endpoint that calls this is AllowAny and unauthenticated
        so it's the most-hit query on the donation flow - every
        page-load of /donate-audio or /donate-handwriting fires it.

        Race note: another writer can flip a row to RESERVED between
        the count() and the offset select, so the offset can fall off
        the end of a now-smaller AVAILABLE set. We fetch with
        `[offset:offset+1].first()` and re-roll once on miss; if both
        attempts come up empty (extreme cold case - the entire pool
        churned between calls) we surface NoAvailableTextError.
        """
        from .text_lifecycle import NoAvailableTextError

        qs = self.filter(status=TextAvailabilityStatus.AVAILABLE)
        # PK ordering keeps OFFSET deterministic (without explicit
        # ordering Postgres returns rows in heap order - fine in
        # practice but technically undefined). UUID PKs are
        # random-distributed enough that offset still samples uniformly.
        qs = qs.order_by("id")
        count = qs.count()
        if count == 0:
            raise NoAvailableTextError()
        for _ in range(2):
            offset = random.randrange(count)
            text = qs[offset : offset + 1].first()
            if text is not None:
                return text
            # Re-roll with the current count in case the pool shrank.
            count = qs.count()
            if count == 0:
                break
        raise NoAvailableTextError()


class AvailableText(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    character_length = models.IntegerField(db_index=True)
    digital_text = models.TextField()
    source_book = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        db_comment=(
            "Book/work this text is an excerpt of; shown to donors as "
            "attribution. Null for standalone / unattributed texts."
        ),
    )
    dialect = models.CharField(
        max_length=24,
        choices=Dialect.choices,
        null=True,
        blank=True,
        db_index=True,
        db_comment=(
            "Curated dialect of this source text; null for legacy / "
            "unlabelled rows. Donor-asserted dialect lives on the "
            "Submission model and can differ from this curated value."
        ),
    )
    status = models.CharField(
        max_length=16,
        choices=TextAvailabilityStatus.choices,
        default=TextAvailabilityStatus.AVAILABLE,
    )
    reserved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        db_index=True,
        related_name="reserved_text",
    )
    reserved_at = models.DateTimeField(null=True, blank=True, db_index=True)
    reservation_token = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_index=True,
        db_comment="Anonymous reservation ownership token",
    )
    reservation_modality = models.CharField(
        max_length=16,
        choices=DonationModality.choices,
        null=True,
        blank=True,
        db_index=True,
        db_comment="Which modality the current reservation belongs to",
    )
    donated_modalities = ArrayField(
        models.CharField(max_length=16, choices=DonationModality.choices),
        default=list,
        blank=True,
        db_comment=(
            "Modalities (audio/handwritten) for which this text has already "
            "been donated. The text leaves the corresponding pool but stays "
            "available for any modality not in this list."
        ),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_comment="Time when the submission was sent",
        db_index=True,
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        db_comment="Change of status of availability",
        db_index=True,
    )

    objects = AvailableTextManager()

    class Meta:
        indexes = [
            GinIndex(
                fields=["donated_modalities"],
                name="availtext_donated_gin",
            ),
        ]

    def __str__(self):
        return str(self.id)

    def save(self, *args, **kwargs):
        self.character_length = len(self.digital_text)
        super().save(*args, **kwargs)

    @property
    def reservation_expires_at(self):
        if self.status != TextAvailabilityStatus.RESERVED or self.reserved_at is None:
            return None
        ttl_hours = max(1, int(getattr(settings, "TEXT_RESERVATION_TTL_HOURS", 24)))
        return self.reserved_at + timedelta(hours=ttl_hours)


class HandwrittenSubmission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        db_index=True,
        related_name="handwritten_submissions",
    )
    status = models.CharField(
        max_length=16,
        choices=SubmissionStatus.choices,
        default=SubmissionStatus.PENDING,
    )
    rejection_reason = models.TextField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_index=True,
        null=True,
        blank=True,
        related_name="handwritten_reviewer",
    )
    image_file = models.ImageField(upload_to="handwritten_submissions/%Y/%m/%d/")
    type_of_text = models.CharField(
        max_length=16,
        choices=HandwrittenTextOrigin.choices,
        default=HandwrittenTextOrigin.SYSTEM,
    )
    digital_text = models.TextField()
    source_digital_text = models.ForeignKey(
        AvailableText,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="handwritten_submissions_text",
    )
    source_text_file = models.FileField(
        upload_to="submission_sources/handwritten/%Y/%m/%d/",
        null=True,
        blank=True,
        db_comment=(
            "Optional PDF/PNG/JPG of the source text the donor uploaded "
            "in self-text mode. Null when the donor typed the text or "
            "is donating against a system text."
        ),
    )
    dialect = models.CharField(
        max_length=24,
        choices=Dialect.choices,
        null=True,
        blank=True,
        db_index=True,
        db_comment=(
            "Donor-asserted dialect at submit time. Independent from "
            "AvailableText.dialect; useful for capturing the donor's "
            "actual reading/writing style which may differ from the "
            "source text's regional dialect."
        ),
    )
    is_digital = models.BooleanField(
        null=True,
        blank=True,
        db_comment=(
            "Whether the uploaded source_text_file has a text layer "
            "(searchable PDF) vs needs OCR (image / scanned PDF). "
            "Donor-asserted in the submit overlay; server probes the "
            "file and overrides if wrong. Null when no source_text_file."
        ),
    )
    source_text_file_page_count = models.PositiveIntegerField(
        null=True,
        blank=True,
        db_comment=(
            "Pages in the uploaded source_text_file (PyMuPDF for PDF; null for "
            "images, which score as a single image). Drives the per-page "
            "donation reward, mirroring raw-text bulk donations."
        ),
    )
    character_length = models.IntegerField(db_index=True)
    awarded_points = models.PositiveIntegerField(default=0, db_index=True)
    owner_ip_hash = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_index=True,
        db_comment=(
            "SHA-256 hex of the submitter's client IP at submit time. Raw IP "
            "never persisted (GDPR). Used by the community-review same-IP guard."
        ),
    )
    review_count = models.PositiveIntegerField(
        default=0,
        db_index=True,
        db_comment="Community reviews received (denormalized; capped at 10).",
    )
    review_answer_tallies = models.JSONField(
        default=dict,
        blank=True,
        db_comment=(
            "Per-question preferred-answer counts {question_id: count}. The "
            "review decision is derived from these (≥7 of 10 per category ⇒ "
            "accepted; a category that can't reach 7 ⇒ rejected)."
        ),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_comment="Time when the submission was sent",
        db_index=True,
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        db_comment="Change of status of submission",
        db_index=True,
    )

    def __str__(self):
        return str(self.id)

    def save(self, *args, **kwargs):
        self.character_length = len(self.digital_text)
        super().save(*args, **kwargs)

    class Meta:
        # #85 - at most ONE active handwritten submission per (donor,
        # source_text). Active = PENDING or ACCEPTED. REJECTED rows are
        # excluded so a donor whose first attempt was rejected (e.g. bad
        # photo) can retry. Anonymous donors (owner IS NULL) and self-text
        # submissions (source_digital_text IS NULL) are not constrained.
        constraints = [
            models.UniqueConstraint(
                fields=("owner", "source_digital_text"),
                condition=models.Q(
                    owner__isnull=False,
                    source_digital_text__isnull=False,
                    status__in=[
                        SubmissionStatus.PENDING,
                        SubmissionStatus.ACCEPTED,
                    ],
                ),
                name="unique_active_handwritten_per_user_per_text",
            ),
        ]


class HandwrittenSubmissionImage(models.Model):
    submission = models.ForeignKey(
        HandwrittenSubmission,
        on_delete=models.CASCADE,
        related_name="images",
        db_index=True,
    )
    image_file = models.ImageField(upload_to="handwritten_submissions/%Y/%m/%d/")
    position = models.PositiveIntegerField(default=0, db_index=True)

    class Meta:
        ordering = ("position", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("submission", "position"),
                name="unique_handwritten_submission_image_position",
            )
        ]

    def __str__(self):
        return f"{self.submission_id}:{self.position}"


class AudioSubmission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        db_index=True,
        related_name="audio_submissions",
    )
    status = models.CharField(
        max_length=16,
        choices=SubmissionStatus.choices,
        default=SubmissionStatus.PENDING,
    )
    rejection_reason = models.TextField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_index=True,
        null=True,
        blank=True,
        related_name="audio_reviewer",
    )
    audio_file = models.FileField(upload_to="audio_submissions/%Y/%m/%d/")
    type_of_text = models.CharField(
        max_length=16,
        choices=HandwrittenTextOrigin.choices,
        default=HandwrittenTextOrigin.SYSTEM,
        db_comment=(
            "Reuses the HandwrittenTextOrigin enum (system|user) since "
            "the values are modality-neutral. Class rename to "
            "SourceTextOrigin is deferred to a later cleanup."
        ),
    )
    digital_text = models.TextField()
    source_digital_text = models.ForeignKey(
        AvailableText,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audio_submissions_text",
    )
    source_text_file = models.FileField(
        upload_to="submission_sources/audio/%Y/%m/%d/",
        null=True,
        blank=True,
        db_comment=(
            "Optional PDF/PNG/JPG of the source text the donor uploaded "
            "in self-text mode. Null when the donor typed the text or "
            "is donating against a system text."
        ),
    )
    dialect = models.CharField(
        max_length=24,
        choices=Dialect.choices,
        null=True,
        blank=True,
        db_index=True,
        db_comment=(
            "Donor-asserted dialect at submit time. Independent from "
            "AvailableText.dialect; captures the donor's actual spoken "
            "style which may differ from the source text's regional "
            "dialect."
        ),
    )
    is_digital = models.BooleanField(
        null=True,
        blank=True,
        db_comment=(
            "Whether the uploaded source_text_file has a text layer "
            "(searchable PDF) vs needs OCR. Donor-asserted in the "
            "submit overlay; server probes the file and overrides if "
            "wrong. Null when no source_text_file."
        ),
    )
    source_text_file_page_count = models.PositiveIntegerField(
        null=True,
        blank=True,
        db_comment=(
            "Pages in the uploaded source_text_file (PyMuPDF for PDF; null for "
            "images, which score as a single image). Drives the per-page "
            "donation reward, mirroring raw-text bulk donations."
        ),
    )
    character_length = models.IntegerField(db_index=True)
    awarded_points = models.PositiveIntegerField(default=0, db_index=True)
    audio_duration = models.IntegerField(
        db_index=True, null=True, blank=True
    )  # in seconds
    owner_ip_hash = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_index=True,
        db_comment=(
            "SHA-256 hex of the submitter's client IP at submit time. Raw IP "
            "never persisted (GDPR). Used by the community-review same-IP guard."
        ),
    )
    review_count = models.PositiveIntegerField(
        default=0,
        db_index=True,
        db_comment="Community reviews received (denormalized; capped at 10).",
    )
    review_answer_tallies = models.JSONField(
        default=dict,
        blank=True,
        db_comment=(
            "Per-question preferred-answer counts {question_id: count}. The "
            "review decision is derived from these (≥7 of 10 per category ⇒ "
            "accepted; a category that can't reach 7 ⇒ rejected)."
        ),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_comment="Time when the submission was sent",
        db_index=True,
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        db_comment="Change of status of submission",
        db_index=True,
    )

    def __str__(self):
        return str(self.id)

    def save(self, *args, **kwargs):
        self.character_length = len(self.digital_text)
        super().save(*args, **kwargs)

    class Meta:
        # #85 - at most ONE active audio submission per (donor, source_text).
        # See the matching constraint on HandwrittenSubmission for rationale.
        constraints = [
            models.UniqueConstraint(
                fields=("owner", "source_digital_text"),
                condition=models.Q(
                    owner__isnull=False,
                    source_digital_text__isnull=False,
                    status__in=[
                        SubmissionStatus.PENDING,
                        SubmissionStatus.ACCEPTED,
                    ],
                ),
                name="unique_active_audio_per_user_per_text",
            ),
        ]


class OCRSubmission(models.Model):
    DRAFT_EDITABLE_STATUSES = {
        OCRSubmissionStatus.PROCESSING,
        OCRSubmissionStatus.READY,
        OCRSubmissionStatus.EDITED,
        OCRSubmissionStatus.FAILED,
    }

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        db_index=True,
        related_name="ocr_submissions",
    )
    status = models.CharField(
        max_length=16,
        choices=OCRSubmissionStatus.choices,
        default=OCRSubmissionStatus.PROCESSING,
        db_index=True,
    )
    notification_email = models.EmailField(
        null=True,
        blank=True,
        db_comment="Optional email to notify when full OCR processing finishes",
    )
    document_name = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_comment="Original filename of the uploaded document, set on upload; "
        "shown in the editor (resume) and the /profile list instead of the job id.",
    )

    preview_pdf = models.FileField(
        upload_to="ocr_submissions/%Y/%m/%d/previews/",
        null=True,
        blank=True,
    )
    preprocessed_images = models.JSONField(
        default=list,
        db_comment="List of paths to letterboxed 2480x3508 PNG images",
    )

    initial_ocr_json = models.JSONField(
        null=True,
        blank=True,
        db_comment="Raw OCR output from Tesseract pipeline, set once",
    )
    latest_ocr_json = models.JSONField(
        null=True,
        blank=True,
        db_comment="Latest edited OCR JSON from frontend, updated on each PATCH",
    )

    page_count = models.IntegerField(
        default=0,
        db_index=True,
    )
    processed_page_count = models.PositiveIntegerField(default=0, db_index=True)
    completed_batch_count = models.PositiveIntegerField(default=0, db_index=True)
    total_batch_count = models.PositiveIntegerField(default=1, db_index=True)
    awarded_points = models.PositiveIntegerField(default=0, db_index=True)
    celery_task_id = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        db_comment="Celery task ID for polling/revoking the OCR task",
    )
    owner_token = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_comment=(
            "Anonymous ownership token (secrets.token_hex(32)). Minted at "
            "create-time when owner is null and required as the "
            "X-OCR-Submission-Token header on every subsequent call. Never "
            "logged or echoed in responses beyond the initial header."
        ),
    )
    owner_ip_hash = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_index=True,
        db_comment=(
            "SHA-256 hex of the submitter's client IP at upload time. Raw "
            "IP is never persisted (GDPR). Used by the per-IP concurrent-"
            "submission throttle to count in-flight PROCESSING rows for "
            "an anonymous actor."
        ),
    )
    error_message = models.TextField(
        null=True,
        blank=True,
        db_comment=(
            "Human-readable failure reason. Set by the task except branch, "
            "the WorkerLostError signal handler, or the janitor when a "
            "PROCESSING row is reaped past CELERY_TASK_TIME_LIMIT."
        ),
    )
    completion_email_sent_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        db_comment="Set when the final OCR completion email has been sent",
    )
    completed_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        db_comment="Set when final searchable PDF generation is completed",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_comment="Time when the submission was created",
        db_index=True,
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        db_comment="Time of last edit to OCR data",
        db_index=True,
    )

    def __str__(self):
        return str(self.id)

    @property
    def ocr_complete(self):
        return self.initial_ocr_json is not None

    @property
    def effective_json(self):
        return self.latest_ocr_json or self.initial_ocr_json

    @property
    def final_pdf_path(self) -> Path:
        return (
            Path(settings.MEDIA_ROOT)
            / "ocr_submissions"
            / str(self.id)
            / "final_searchable.pdf"
        )

    @property
    def downloadable_pdf_path(self):
        final_pdf_path = self.final_pdf_path
        if final_pdf_path.exists():
            return final_pdf_path
        legacy_single_page_path = final_pdf_path.parent / "page_1_searchable.pdf"
        if legacy_single_page_path.exists():
            return legacy_single_page_path
        return None

    @property
    def download_expires_at(self):
        if self.status != OCRSubmissionStatus.COMPLETED:
            return None
        completed_ref = self.completed_at or self.updated_at
        if completed_ref is None:
            return None
        retention_days = max(
            1, int(getattr(settings, "OCR_DOWNLOAD_RETENTION_DAYS", 10))
        )
        return completed_ref + timedelta(days=retention_days)

    @property
    def is_download_available(self) -> bool:
        expires_at = self.download_expires_at
        if expires_at is None:
            return False
        return timezone.now() <= expires_at and self.downloadable_pdf_path is not None

    @property
    def draft_edit_expires_at(self):
        if self.status not in self.DRAFT_EDITABLE_STATUSES:
            return None
        if self.created_at is None:
            return None
        retention_days = max(
            1, int(getattr(settings, "OCR_DOWNLOAD_RETENTION_DAYS", 10))
        )
        return self.created_at + timedelta(days=retention_days)

    @property
    def is_draft_edit_available(self) -> bool:
        expires_at = self.draft_edit_expires_at
        if expires_at is None:
            return False
        return timezone.now() <= expires_at


class RawTextDonation(models.Model):
    """Pure drag-and-drop donation: a donor sends one or more files (PDFs,
    images, Word docs) and we store them as-is for admin review. No OCR,
    no transcription, no editor. Sits beside OCRSubmission rather than
    inside it because OCRSubmission's lifecycle has eight states scoped
    to the Tesseract pipeline; coercing a raw upload into that flow
    would force the donor's submission to pretend it's PROCESSING with
    no pipeline behind it.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        db_index=True,
        related_name="raw_text_donations",
    )
    status = models.CharField(
        max_length=16,
        choices=SubmissionStatus.choices,
        default=SubmissionStatus.PENDING,
        db_index=True,
    )
    rejection_reason = models.TextField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_index=True,
        null=True,
        blank=True,
        related_name="raw_text_donations_reviewer",
    )
    awarded_points = models.PositiveIntegerField(default=0, db_index=True)
    owner_token = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_comment=(
            "Anonymous ownership token (secrets.token_hex(32)). Minted at "
            "create-time when owner is null; the donor presents it via the "
            "X-Raw-Text-Donation-Token header on any subsequent file fetch."
        ),
    )
    owner_ip_hash = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_index=True,
        db_comment=(
            "SHA-256 hex of the submitter's client IP at upload time. "
            "Raw IP never persisted (GDPR). Used by the per-IP rate "
            "throttle to identify anonymous repeat abusers."
        ),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        db_index=True,
    )

    def __str__(self):
        return str(self.id)


class RawTextDonationFile(models.Model):
    donation = models.ForeignKey(
        RawTextDonation,
        on_delete=models.CASCADE,
        related_name="files",
        db_index=True,
    )
    file = models.FileField(upload_to="raw_text_donations/%Y/%m/%d/")
    original_filename = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=128)
    size_bytes = models.PositiveBigIntegerField()
    content_hash = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_index=True,
        db_comment=(
            "SHA-256 hex of the file bytes; used to reject 1:1 duplicate "
            "donations. Null for legacy rows / files whose bytes could not "
            "be re-read during backfill."
        ),
    )
    page_count = models.PositiveIntegerField(
        default=1,
        db_comment=(
            "Billable page count, computed at upload. Exact for PDFs "
            "(PyMuPDF), a cheap estimate for Word docs, and 1 for images "
            "(which are scored at a flat per-image rate). Drives raw-text "
            "leaderboard points; see leaderboard_points.compute_raw_text_points."
        ),
    )
    position = models.PositiveIntegerField(default=0, db_index=True)
    status = models.CharField(
        max_length=16,
        choices=SubmissionStatus.choices,
        default=SubmissionStatus.PENDING,
        db_index=True,
        db_comment=(
            "Per-document community-review status. The parent donation's status "
            "is a rollup of its files (all accepted ⇒ accepted, all rejected ⇒ "
            "rejected, else pending)."
        ),
    )
    review_count = models.PositiveIntegerField(
        default=0,
        db_index=True,
        db_comment="Community reviews received for THIS document (capped at 10).",
    )
    review_answer_tallies = models.JSONField(
        default=dict,
        blank=True,
        db_comment=(
            "Per-question preferred-answer counts {question_id: count} for THIS "
            "document. Decision derived from these (≥7 of 10 per category ⇒ "
            "accepted; a category that can't reach 7 ⇒ rejected)."
        ),
    )

    class Meta:
        ordering = ("position", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("donation", "position"),
                name="unique_raw_text_donation_file_position",
            )
        ]

    def __str__(self):
        return f"{self.donation_id}:{self.original_filename}"


class ScannedTextDocument(models.Model):
    """Admin-curated PDF that's been pre-OCR'd by the backend so users
    can verify it page-by-page. Lives in its own pool - the user-facing
    flow (POST /api/check-scanned/claim/) reserves N pages of the next
    READY document, hands the user the existing OCR editor in
    check-only mode, and records their per-page corrections on
    submit. Mirrors many of OCRSubmission's storage conventions
    (preprocessed_images + per-page JSON) so the same render path can
    be reused on the FE.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(
        max_length=255,
        db_comment="Admin-facing label shown in the queue and audit log.",
    )
    source_file = models.FileField(
        upload_to="scanned_text_pool/source/%Y/%m/%d/",
        db_comment="The original admin-uploaded PDF.",
    )
    preprocessed_images = models.JSONField(
        default=list,
        db_comment=(
            "List of paths to letterboxed 2480x3508 PNG images, one per "
            "page. Populated by prepare_scanned_text_document."
        ),
    )
    initial_ocr_json = models.JSONField(
        null=True,
        blank=True,
        db_comment=(
            "Pre-computed Tesseract output for the full document, set "
            "once by prepare_scanned_text_document. User claims reserve "
            "a slice of pages and edit copies of these entries."
        ),
    )
    page_count = models.PositiveIntegerField(default=0, db_index=True)
    claimed_page_indices = ArrayField(
        models.PositiveIntegerField(),
        default=list,
        db_comment=(
            "0-indexed pages currently leased to in-flight claims. "
            "Append on claim, remove on submit/cancel/expire."
        ),
    )
    verified_page_indices = ArrayField(
        models.PositiveIntegerField(),
        default=list,
        db_comment=(
            "0-indexed pages that have been checked + submitted at "
            "least once. Documents are exhausted when this list "
            "covers every page index."
        ),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_index=True,
        null=True,
        blank=True,
        related_name="scanned_text_documents_created",
        db_comment="The staff member who uploaded the document.",
    )
    status = models.CharField(
        max_length=16,
        choices=ScannedTextDocumentStatus.choices,
        default=ScannedTextDocumentStatus.PROCESSING,
        db_index=True,
    )
    error_message = models.TextField(
        null=True,
        blank=True,
        db_comment="Set when prepare_scanned_text_document fails terminally.",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    def __str__(self):
        return f"{self.title} ({self.id})"

    @property
    def has_unclaimed_pages(self) -> bool:
        if self.status != ScannedTextDocumentStatus.READY:
            return False
        unavailable = set(self.claimed_page_indices) | set(self.verified_page_indices)
        return len(unavailable) < (self.page_count or 0)


class ScannedTextCheck(models.Model):
    """Per-user claim against a ScannedTextDocument. Holds a lease on N
    consecutive un-checked pages with a TTL (settings.
    SCANNED_TEXT_CLAIM_TTL_HOURS); on submit the user's per-page edits
    are persisted here and the pages move from the document's
    `claimed_page_indices` into `verified_page_indices`.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        ScannedTextDocument,
        on_delete=models.PROTECT,
        related_name="checks",
        db_index=True,
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        db_index=True,
        related_name="scanned_text_checks",
    )
    owner_token = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_comment=(
            "Anonymous claim token (secrets.token_hex(32)). Presented "
            "via X-Scanned-Text-Claim-Token on subsequent calls."
        ),
    )
    owner_ip_hash = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_index=True,
    )
    claimed_page_indices = ArrayField(
        models.PositiveIntegerField(),
        default=list,
        db_comment=(
            "0-indexed pages this claim leased from the document. Order "
            "preserved so the FE displays them sequentially."
        ),
    )
    latest_ocr_json = models.JSONField(
        null=True,
        blank=True,
        db_comment=(
            "User-edited copies of the document's per-page JSON, scoped "
            "to claimed_page_indices. Updated on PATCH /update/, "
            "frozen on submit."
        ),
    )
    status = models.CharField(
        max_length=16,
        choices=ScannedTextCheckStatus.choices,
        default=ScannedTextCheckStatus.ACTIVE,
        db_index=True,
    )
    awarded_points = models.PositiveIntegerField(default=0, db_index=True)
    claimed_at = models.DateTimeField(auto_now_add=True, db_index=True)
    expires_at = models.DateTimeField(
        db_index=True,
        db_comment=(
            "claimed_at + settings.SCANNED_TEXT_CLAIM_TTL_HOURS. After "
            "this point the beat-scheduled janitor releases the pages."
        ),
    )
    submitted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    def __str__(self):
        return str(self.id)


class DonationReview(models.Model):
    """One community review of one review UNIT. Donations are three separate
    models (audio/handwritten/raw_text), so the target is a manual polymorphic
    (donation_type, donation_id) pair rather than an FK.

    For audio/handwritten the unit is the whole submission (reviewed_file is
    NULL). For raw_text the unit is a single document: donation_id still points
    at the parent RawTextDonation (for grouping + the media path) and
    reviewed_file points at the specific RawTextDonationFile being reviewed.

    The decision is derived from the yes/no `answers` alone - there is no
    separate accept/reject vote. Each question is tallied independently across a
    unit's up-to-10 reviews (see review_answer_tallies on the unit): a question
    accepts at 7 preferred answers, the unit accepts only when all of its
    questions pass, and rejects as soon as any one can no longer reach 7. The
    reviewer is credited 35% of the unit's intrinsic point value instantly
    (snapshot in awarded_points), independent of the eventual outcome."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    donation_type = models.CharField(
        max_length=16,
        choices=DonationReviewType.choices,
        db_index=True,
    )
    donation_id = models.UUIDField(db_index=True)
    reviewed_file = models.ForeignKey(
        "RawTextDonationFile",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        db_index=True,
        related_name="reviews",
        db_comment=(
            "The reviewed document for raw_text reviews (the per-file review "
            "unit). NULL for audio/handwritten, whose unit is the whole "
            "submission."
        ),
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        db_index=True,
        related_name="donation_reviews",
    )
    reviewer_ip_hash = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_comment="SHA-256 hex of the reviewer's IP at review time (GDPR: raw IP not stored).",
    )
    answers = models.JSONField(
        default=dict,
        blank=True,
        db_comment=(
            "Yes/no questionnaire answers keyed by question id. Authoritative - "
            "the donation decision is derived from these (see review_questions.py)."
        ),
    )
    awarded_points = models.PositiveIntegerField(
        default=0,
        db_index=True,
        db_comment="Reviewer reward: round(0.35 * donation intrinsic points), snapshot at review time.",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [
            # A user can review a given unit at most once. nulls_distinct=False
            # so NULL reviewed_file (audio/handwritten) compares equal → one
            # review per donation; for raw_text the file makes it one per file.
            models.UniqueConstraint(
                fields=["donation_type", "donation_id", "reviewed_file", "reviewer"],
                name="uniq_review_per_user_per_unit",
                nulls_distinct=False,
            ),
        ]
        indexes = [
            models.Index(
                fields=["donation_type", "donation_id"],
                name="review_donation_idx",
            ),
            models.Index(
                fields=["donation_type", "reviewed_file"],
                name="review_reviewed_file_idx",
            ),
        ]

    def __str__(self):
        return f"{self.donation_type}:{self.donation_id} by {self.reviewer_id}"


class OcrServiceJob(models.Model):
    """A job submitted through the public OCR-service API (professors / the
    platform, authenticated by a shared header), proxied to the private OCR
    engine on the GPU box over Tailscale. This row tracks the job for auditing /
    quotas; the engine owns the actual artifacts (searchable PDF + word JSON) and
    is the source of truth for progress. `engine_job_id` maps this row to it."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    engine_job_id = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_index=True,
        db_comment="Job id returned by the OCR engine; maps this row to engine state.",
    )
    status = models.CharField(
        max_length=16,
        choices=OcrServiceJobStatus.choices,
        default=OcrServiceJobStatus.QUEUED,
        db_index=True,
    )
    requester_label = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_comment="Prefix of the shared API key that submitted this, for auditing / quotas.",
    )
    document_name = models.CharField(max_length=255, blank=True, default="")
    page_count = models.PositiveIntegerField(default=0)
    processed_page_count = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"OcrServiceJob {self.id} ({self.status})"


class PublicApiKey(models.Model):
    """A DB-issued API key for a public-donation crawler (coworkers' AI
    crawlers). The raw secret is shown ONCE at creation (via the
    `create_public_api_key` management command / admin action) and only its
    SHA-256 is persisted; requests present the raw key on the
    `X-Donation-Api-Key` header and are attributed to this row.

    This is the DB-backed counterpart to the env-based OCR-service shared keys
    (`settings.OCR_SERVICE_SHARED_KEYS`): several coworkers each get a labelled,
    individually revocable key with its own attribution + quota.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    label = models.CharField(
        max_length=120,
        unique=True,
        db_comment="Human name for the crawler this key belongs to (admin-facing).",
    )
    key_prefix = models.CharField(
        max_length=12,
        db_index=True,
        db_comment="First chars of the raw key, for admin display / lookup. Not a secret.",
    )
    key_hash = models.CharField(
        max_length=64,
        unique=True,
        db_index=True,
        db_comment="SHA-256 hex of the raw key. The raw key is never stored.",
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issued_public_api_keys",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    last_used_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        state = "active" if self.is_active else "revoked"
        return f"{self.label} ({self.key_prefix}… {state})"

    @staticmethod
    def hash_key(raw_key: str) -> str:
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    @classmethod
    def issue(
        cls, *, label: str, created_by=None, raw_key: str | None = None
    ) -> tuple["PublicApiKey", str]:
        """Mint a new key. Returns (row, raw_key). The raw key is the ONLY time
        the secret is available — store the returned value, not the row.

        `raw_key` lets a caller supply the secret instead of generating one, for a
        shared key handed to a known group (e.g. a class of students). Prefer the
        generated default: a chosen secret is usually shorter and guessable, and a
        shared one cannot be revoked for a single holder — issue per-holder keys
        whenever you can, since each row revokes independently via `is_active`.
        """
        raw_key = raw_key or secrets.token_hex(32)
        row = cls.objects.create(
            label=label,
            key_prefix=raw_key[:8],
            key_hash=cls.hash_key(raw_key),
            created_by=created_by,
        )
        return row, raw_key


def public_donation_upload_to(instance, filename):
    """`public_donations/<type>/%Y/%m/%d/<filename>`. Gated media path — served
    through donations.protected_media, never public (avatars are the only public
    media). Bytes are optional on a public donation (URL is always kept)."""
    now = timezone.now()
    ctype = instance.content_type or "unknown"
    return f"public_donations/{ctype}/{now:%Y/%m/%d}/{filename}"


class PublicDonation(models.Model):
    """One item donated through the public donation API by an AI crawler or the
    browser extension. Discriminated by `content_type` (text/image/video/audio).

    Auto-accept moderation (no human review queue): dedup + a language gate
    decide the status. Only logged-in owners earn points. Provenance
    (`source_url`, `license`, detected language) is captured for every item —
    nothing else in the schema carries this, which is why this is a new model
    rather than an extension of RawTextDonation.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content_type = models.CharField(
        max_length=16,
        choices=PublicContentType.choices,
        db_index=True,
    )
    status = models.CharField(
        max_length=16,
        choices=PublicDonationStatus.choices,
        default=PublicDonationStatus.PENDING,
        db_index=True,
    )
    rejection_reason = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_comment="Machine reason when status=rejected (e.g. 'duplicate', 'not_macedonian').",
    )

    # --- Provenance (new to this model) -------------------------------------
    source_url = models.URLField(
        max_length=2000,
        db_comment="Page (or asset) URL the content was found on. Always required.",
    )
    source_domain = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_index=True,
        db_comment="Registrable domain of source_url, derived server-side.",
    )
    page_title = models.CharField(max_length=512, blank=True, default="")
    page_language_asserted = models.CharField(
        max_length=16,
        blank=True,
        default="",
        db_comment="Language the donor/crawler claims (advisory; not the gate).",
    )
    license = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_comment="Rights/licence string if the donor supplied one (advisory).",
    )
    retrieved_at = models.DateTimeField(
        null=True,
        blank=True,
        db_comment="When the crawler fetched the content (distinct from created_at).",
    )

    # --- Language gate ------------------------------------------------------
    detected_language = models.CharField(max_length=16, blank=True, default="")
    language_confidence = models.FloatField(null=True, blank=True)
    language_checked_at = models.DateTimeField(null=True, blank=True)

    # --- Text content -------------------------------------------------------
    text_content = models.TextField(null=True, blank=True)
    character_length = models.IntegerField(default=0, db_index=True)
    word_count = models.IntegerField(default=0)

    # --- Media content (bytes optional; source_url/media_url always kept) ---
    media_url = models.URLField(
        max_length=2000,
        blank=True,
        default="",
        db_comment="Direct asset URL when distinct from source_url (the page).",
    )
    file = models.FileField(
        upload_to=public_donation_upload_to,
        null=True,
        blank=True,
        db_comment="Optional stored bytes (gated). Null = we hold only the URL.",
    )
    mime_type = models.CharField(max_length=128, blank=True, default="")
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    duration_seconds = models.FloatField(null=True, blank=True)
    caption = models.TextField(
        null=True,
        blank=True,
        db_comment="Alt text / caption / transcript, if the crawler supplied one.",
    )

    # --- Dedup --------------------------------------------------------------
    content_hash = models.CharField(
        max_length=64,
        db_index=True,
        db_comment=(
            "SHA-256 dedup key: normalized text for text; file bytes for media "
            "with bytes; normalized asset URL for URL-only media."
        ),
    )

    # --- Attribution --------------------------------------------------------
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        db_index=True,
        related_name="public_donations",
        db_comment="Set when donated via a logged-in Bearer token. Null for crawler/anon.",
    )
    api_key = models.ForeignKey(
        PublicApiKey,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_index=True,
        related_name="donations",
    )
    requester_label = models.CharField(
        max_length=120,
        blank=True,
        default="",
        db_index=True,
        db_comment="Snapshot of the api_key label at donation time (survives key deletion).",
    )
    owner_ip_hash = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_index=True,
        db_comment="SHA-256 of client IP (GDPR: raw IP never stored).",
    )
    user_agent = models.CharField(max_length=512, blank=True, default="")

    awarded_points = models.PositiveIntegerField(default=0, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["content_type", "status", "-created_at"],
                name="publicdon_type_status_idx",
            ),
            models.Index(
                fields=["owner", "-created_at"],
                name="publicdon_owner_idx",
            ),
        ]
        constraints = [
            # Global dedup: a given content hash may back at most one
            # non-rejected donation. Rejected rows don't block a legitimate
            # later re-donation. Prevents the check-then-insert race in the view.
            models.UniqueConstraint(
                fields=["content_hash"],
                condition=~models.Q(status=PublicDonationStatus.REJECTED),
                name="uniq_public_donation_active_content_hash",
            ),
        ]

    def __str__(self):
        return f"PublicDonation {self.id} ({self.content_type}/{self.status})"

    @property
    def is_media(self) -> bool:
        return self.content_type in {
            PublicContentType.IMAGE,
            PublicContentType.VIDEO,
            PublicContentType.AUDIO,
        }

