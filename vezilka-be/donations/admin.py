"""Vezilka donations admin (django-unfold powered).

Every ModelAdmin here inherits from `unfold.admin.ModelAdmin` so the
shell, tabs, badges, and filters render consistently. The colored
status pills come from Unfold's `@display(label={...})` decorator;
the existing `format_html` helpers used to roll their own colors
which the unfold display system supersedes.
"""

import json
import logging
import secrets
from collections import Counter

from django.contrib import admin, messages
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _

from unfold.admin import ModelAdmin, TabularInline
from unfold.decorators import action, display
from unfold.contrib.filters.admin import (
    ChoicesDropdownFilter,
    RangeNumericFilter,
)

from .choices import (
    DonationModality,
    DonationReviewType,
    HandwrittenTextOrigin,
    OCRSubmissionStatus,
    OcrServiceJobStatus,
    ScannedTextCheckStatus,
    ScannedTextDocumentStatus,
    SubmissionStatus,
    TextAvailabilityStatus,
)
from .leaderboard_points import (
    sync_audio_submission_points,
    sync_handwritten_submission_points,
    sync_raw_text_donation_points,
)
from .models import (
    AudioSubmission,
    AvailableText,
    DonationReview,
    HandwrittenSubmission,
    HandwrittenSubmissionImage,
    OCRSubmission,
    OcrServiceJob,
    PublicApiKey,
    PublicDonation,
    RawTextDonation,
    RawTextDonationFile,
    ScannedTextCheck,
    ScannedTextDocument,
)

import audit

from .protected_media import admin_media_url
from .review_questions import CATEGORY_PASS, preferred_for

logger = logging.getLogger(__name__)


# #87 - admin review paths (bulk actions + per-row save_model) MUST emit
# the same `donation.status_changed` audit event the DRF admin PUT view
# emits in views.py - otherwise the dashboard's "recent audit feed"
# under-reports activity from the most common review surface (Django
# admin UI) and post-incident "who approved this?" investigations hit a
# hole. The same applies to the OCR admin's cancel / mark-as-failed
# actions, which mirror events the OCR API emits elsewhere
# (`ocr.cancelled`, `ocr.failed`).
def _audit_donation_status_change(
    *, request, submission, modality, previous_status
):
    """Emit donation.status_changed when an admin action flips status."""
    if submission.status == previous_status:
        return
    audit.log(
        "donation.status_changed",
        request=request,
        target=submission,
        metadata={
            "modality": str(modality),
            "from": previous_status,
            "to": submission.status,
            "submission_id": str(submission.pk),
            "via": "django_admin",
        },
    )


# --- Shared Unfold label mappings ------------------------------------------

SUBMISSION_STATUS_LABELS = {
    SubmissionStatus.ACCEPTED.value: "success",
    SubmissionStatus.REJECTED.value: "danger",
    SubmissionStatus.PENDING.value: "warning",
}

TEXT_STATUS_LABELS = {
    TextAvailabilityStatus.AVAILABLE.value: "success",
    TextAvailabilityStatus.RESERVED.value: "warning",
    TextAvailabilityStatus.LOCKED.value: "danger",
    TextAvailabilityStatus.CONSUMED.value: "info",
}

OCR_STATUS_LABELS = {
    OCRSubmissionStatus.PROCESSING.value: "info",
    OCRSubmissionStatus.READY.value: "warning",
    OCRSubmissionStatus.EDITED.value: "warning",
    OCRSubmissionStatus.COMPLETED.value: "success",
    OCRSubmissionStatus.FAILED.value: "danger",
    OCRSubmissionStatus.CANCELLED.value: "info",
}

OCR_SERVICE_STATUS_LABELS = {
    OcrServiceJobStatus.QUEUED.value: "warning",
    OcrServiceJobStatus.PROCESSING.value: "info",
    OcrServiceJobStatus.READY.value: "success",
    OcrServiceJobStatus.FAILED.value: "danger",
}


def _short(uuid_value):
    return str(uuid_value)[:8]


_ANONYMOUS_OWNER_HTML = mark_safe(
    '<span class="text-font-subtle-light dark:text-font-subtle-dark italic">- anonymous -</span>'
)


def _owner_display(obj):
    if obj.owner_id is None:
        return _ANONYMOUS_OWNER_HTML
    label = (
        getattr(obj.owner, "email", None)
        or getattr(obj.owner, "username", None)
        or str(obj.owner_id)
    )
    return format_html(
        '<a href="{}" class="text-primary-600 hover:underline">{}</a>',
        reverse("admin:authorization_user_change", args=[obj.owner_id]),
        label,
    )


class ReviewProgressMixin:
    """Adds a `review_progress` column showing per-question community-review
    progress (preferred answers / threshold, max 10 reviews). Mixed into the
    audio/handwritten/raw-text submission admins; each sets `review_donation_type`
    so every category is listed even at zero preferred answers."""

    review_donation_type = None

    @display(description=_("Community review"), ordering="review_count")
    def review_progress(self, obj):
        total = obj.review_count or 0
        if total == 0:
            return "-"
        tally = obj.review_answer_tallies or {}
        ids = preferred_for(self.review_donation_type) or tally
        parts = []
        for qid in ids:
            k = tally.get(qid, 0)
            parts.append(f"{qid} {k}/{CATEGORY_PASS}{' ✓' if k >= CATEGORY_PASS else ''}")
        return format_html("{} rev · {}", total, " · ".join(parts))


# ---------------------------------------------------------------------------
# AvailableText
# ---------------------------------------------------------------------------


class DonatedModalitiesFilter(admin.SimpleListFilter):
    """Filter source texts by which modalities have been donated."""

    title = _("Donated modalities")
    parameter_name = "donated_modalities_state"

    def lookups(self, request, model_admin):
        return (
            ("both", _("Both donated")),
            ("audio", _("Audio only")),
            ("handwritten", _("Handwritten only")),
            ("none", _("Neither")),
        )

    def queryset(self, request, queryset):
        v = self.value()
        if v == "both":
            return queryset.filter(
                donated_modalities__contains=[
                    DonationModality.AUDIO,
                    DonationModality.HANDWRITTEN,
                ]
            )
        if v == "audio":
            return queryset.filter(
                donated_modalities__contains=[DonationModality.AUDIO]
            ).exclude(
                donated_modalities__contains=[DonationModality.HANDWRITTEN]
            )
        if v == "handwritten":
            return queryset.filter(
                donated_modalities__contains=[DonationModality.HANDWRITTEN]
            ).exclude(donated_modalities__contains=[DonationModality.AUDIO])
        if v == "none":
            return queryset.filter(donated_modalities=[])
        return queryset


@admin.register(AvailableText)
class AvailableTextAdmin(ModelAdmin):
    list_display = (
        "short_id_display",
        "text_preview",
        "character_length",
        "dialect",
        "status_badge",
        "modality_badges",
        "created_at",
    )
    list_filter = (
        ("status", ChoicesDropdownFilter),
        DonatedModalitiesFilter,
        ("dialect", ChoicesDropdownFilter),
        ("character_length", RangeNumericFilter),
        "created_at",
    )
    search_fields = ("id", "digital_text")
    ordering = ("-created_at",)
    readonly_fields = (
        "id",
        "character_length",
        "reserved_by",
        "reserved_at",
        "reservation_token",
        "reservation_modality",
        "donated_modalities",
        "created_at",
        "updated_at",
        "audio_submission_summary",
        "handwritten_submission_summary",
    )
    list_per_page = 25
    actions = ["force_release_reservation"]

    fieldsets = (
        (
            None,
            {
                "fields": (
                    "id",
                    "digital_text",
                    "character_length",
                    "dialect",
                    "status",
                    "reservation_modality",
                    "reserved_by",
                    "reserved_at",
                    "reservation_token",
                    "donated_modalities",
                    "created_at",
                    "updated_at",
                ),
            },
        ),
        (
            _("Submissions against this text"),
            {
                "fields": (
                    "audio_submission_summary",
                    "handwritten_submission_summary",
                ),
            },
        ),
    )

    @display(description=_("ID"))
    def short_id_display(self, obj):
        return _short(obj.id)

    @display(description=_("Text"))
    def text_preview(self, obj):
        return (
            obj.digital_text[:80] + "…"
            if len(obj.digital_text) > 80
            else obj.digital_text
        )

    @display(
        description=_("Status"),
        ordering="status",
        label=TEXT_STATUS_LABELS,
    )
    def status_badge(self, obj):
        return obj.status

    @display(description=_("Modalities"))
    def modality_badges(self, obj):
        audio_done = DonationModality.AUDIO in (obj.donated_modalities or [])
        hw_done = DonationModality.HANDWRITTEN in (obj.donated_modalities or [])
        return format_html(
            '<span class="vezilka-pill" style="background:{};color:{};">'
            '<span class="material-symbols-outlined">mic</span></span>'
            '<span class="vezilka-pill" style="background:{};color:{};margin-left:4px;">'
            '<span class="material-symbols-outlined">edit_note</span></span>',
            "#d1fae5" if audio_done else "#f3f4f6",
            "#065f46" if audio_done else "#9ca3af",
            "#d1fae5" if hw_done else "#f3f4f6",
            "#065f46" if hw_done else "#9ca3af",
        )

    @display(description=_("Audio submissions"))
    def audio_submission_summary(self, obj):
        count = obj.audio_submissions_text.count()
        url = (
            reverse("admin:donations_audiosubmission_changelist")
            + f"?source_digital_text__id__exact={obj.id}"
        )
        return format_html('{} - <a href="{}">view all</a>', count, url)

    @display(description=_("Handwritten submissions"))
    def handwritten_submission_summary(self, obj):
        count = obj.handwritten_submissions_text.count()
        url = (
            reverse("admin:donations_handwrittensubmission_changelist")
            + f"?source_digital_text__id__exact={obj.id}"
        )
        return format_html('{} - <a href="{}">view all</a>', count, url)

    @action(
        description=_("Force-release reservation"),
        icon="lock_open",
    )
    def force_release_reservation(self, request, queryset):
        released = 0
        for text in queryset.filter(status=TextAvailabilityStatus.RESERVED):
            text.status = TextAvailabilityStatus.AVAILABLE
            text.reserved_by = None
            text.reserved_at = None
            text.reservation_token = None
            text.reservation_modality = None
            text.save(
                update_fields=[
                    "status",
                    "reserved_by",
                    "reserved_at",
                    "reservation_token",
                    "reservation_modality",
                    "updated_at",
                ]
            )
            released += 1
        self.message_user(
            request,
            _(f"{released} reservation(s) released."),
            level=messages.SUCCESS,
        )


# ---------------------------------------------------------------------------
# HandwrittenSubmission
# ---------------------------------------------------------------------------


class HandwrittenSubmissionImageInline(TabularInline):
    model = HandwrittenSubmissionImage
    extra = 0
    fields = ("position", "image_thumb")
    readonly_fields = ("position", "image_thumb")
    can_delete = False
    ordering = ("position",)

    @display(description=_("Image"))
    def image_thumb(self, obj):
        # Route through the staff-gated /admin-media/ view, not the raw
        # FieldFile.url (= /media/, now 404 after the #101 media gate).
        if not obj.image_file:
            return "-"
        url = admin_media_url(obj.image_file.name)
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">'
            '<img src="{}" style="height:60px;width:auto;border-radius:6px;" /></a>',
            url,
            url,
        )

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(HandwrittenSubmission)
class HandwrittenSubmissionAdmin(ReviewProgressMixin, ModelAdmin):
    review_donation_type = DonationReviewType.HANDWRITTEN.value
    list_display = (
        "short_id_display",
        "thumbnail",
        "owner_link",
        "status_badge",
        "type_of_text",
        "dialect",
        "character_length",
        "review_progress",
        "reviewed_by",
        "created_at",
    )
    # Join `owner` and `reviewed_by` in the changelist query so the FK
    # accesses in `owner_link` and the `reviewed_by` column don't fire
    # 2 extra queries per row (× list_per_page=25 = 50 extra queries).
    list_select_related = ("owner", "reviewed_by")
    list_filter = (
        ("status", ChoicesDropdownFilter),
        ("type_of_text", ChoicesDropdownFilter),
        ("dialect", ChoicesDropdownFilter),
        "is_digital",
        ("character_length", RangeNumericFilter),
        "created_at",
    )
    autocomplete_fields = ("reviewed_by",)
    search_fields = ("id", "owner__email", "owner__username", "digital_text")
    ordering = ("-created_at",)
    readonly_fields = (
        "id",
        "owner",
        "owner_ip_hash",
        "character_length",
        "awarded_points",
        "review_count",
        "review_answer_tallies",
        "created_at",
        "updated_at",
        "image_preview",
        "source_text_file_link",
    )
    list_per_page = 25
    actions = [
        "approve_submissions",
        "reject_submissions",
        "reassign_to_me",
    ]

    fieldsets = (
        (
            _("Review"),
            {
                "fields": (
                    "id",
                    "owner",
                    "status",
                    "rejection_reason",
                    "reviewed_by",
                    "awarded_points",
                    "created_at",
                    "updated_at",
                    "image_preview",
                    "type_of_text",
                    "digital_text",
                    "source_digital_text",
                    "character_length",
                ),
            },
        ),
        (
            _("Self-text source (when donor supplied their own)"),
            {
                "fields": (
                    "dialect",
                    "is_digital",
                    "source_text_file_link",
                ),
            },
        ),
    )

    inlines = [HandwrittenSubmissionImageInline]

    @display(description=_("ID"))
    def short_id_display(self, obj):
        return _short(obj.id)

    @display(description=_("Owner"))
    def owner_link(self, obj):
        return _owner_display(obj)

    @display(
        description=_("Status"),
        ordering="status",
        label=SUBMISSION_STATUS_LABELS,
    )
    def status_badge(self, obj):
        return obj.status

    @display(description=_("Image"))
    def thumbnail(self, obj):
        if not obj.image_file:
            return "-"
        return format_html(
            '<img src="{}" style="height:40px;width:auto;border-radius:6px;object-fit:cover;" />',
            admin_media_url(obj.image_file.name),
        )

    @display(description=_("Image"))
    def image_preview(self, obj):
        if not obj.image_file:
            return "-"
        return format_html(
            '<img src="{}" style="max-height:280px;max-width:420px;border-radius:8px;" />',
            admin_media_url(obj.image_file.name),
        )

    @display(description=_("Source text file"))
    def source_text_file_link(self, obj):
        if not obj.source_text_file:
            return "-"
        url = admin_media_url(obj.source_text_file.name)
        name = obj.source_text_file.name.rsplit("/", 1)[-1]
        if name.lower().endswith((".png", ".jpg", ".jpeg")):
            return format_html(
                '<a href="{}" target="_blank" rel="noopener">'
                '<img src="{}" style="max-height:200px;max-width:300px;border-radius:6px;" />'
                "<br/>{}</a>",
                url,
                url,
                name,
            )
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">{}</a>', url, name
        )

    @action(description=_("Approve selected submissions"), icon="check_circle")
    def approve_submissions(self, request, queryset):
        updated = 0
        for submission in queryset.exclude(status=SubmissionStatus.ACCEPTED):
            previous_status = submission.status
            submission.status = SubmissionStatus.ACCEPTED
            submission.reviewed_by = request.user
            submission.save(
                update_fields=["status", "reviewed_by", "updated_at"]
            )
            sync_handwritten_submission_points(submission)
            _audit_donation_status_change(
                request=request,
                submission=submission,
                modality=DonationModality.HANDWRITTEN,
                previous_status=previous_status,
            )
            updated += 1
        self.message_user(
            request, _(f"{updated} submission(s) approved."), messages.SUCCESS
        )

    @action(description=_("Reject selected submissions"), icon="cancel")
    def reject_submissions(self, request, queryset):
        updated = 0
        for submission in queryset.exclude(status=SubmissionStatus.REJECTED):
            previous_status = submission.status
            submission.status = SubmissionStatus.REJECTED
            submission.reviewed_by = request.user
            submission.save(
                update_fields=["status", "reviewed_by", "updated_at"]
            )
            sync_handwritten_submission_points(submission)
            _audit_donation_status_change(
                request=request,
                submission=submission,
                modality=DonationModality.HANDWRITTEN,
                previous_status=previous_status,
            )
            updated += 1
        self.message_user(
            request, _(f"{updated} submission(s) rejected."), messages.SUCCESS
        )

    @action(description=_("Reassign to me"), icon="person_pin")
    def reassign_to_me(self, request, queryset):
        updated = queryset.update(reviewed_by=request.user)
        self.message_user(
            request, _(f"{updated} submission(s) reassigned to you."), messages.SUCCESS
        )

    def save_model(self, request, obj, form, change):
        previous_owner_id = None
        previous_status = None
        if change and obj.pk:
            previous_row = (
                HandwrittenSubmission.objects.filter(pk=obj.pk)
                .values("owner_id", "status")
                .first()
            )
            if previous_row:
                previous_owner_id = previous_row["owner_id"]
                previous_status = previous_row["status"]
        super().save_model(request, obj, form, change)
        sync_handwritten_submission_points(obj, previous_owner_id=previous_owner_id)
        if previous_status is not None:
            _audit_donation_status_change(
                request=request,
                submission=obj,
                modality=DonationModality.HANDWRITTEN,
                previous_status=previous_status,
            )


# ---------------------------------------------------------------------------
# AudioSubmission
# ---------------------------------------------------------------------------


@admin.register(AudioSubmission)
class AudioSubmissionAdmin(ReviewProgressMixin, ModelAdmin):
    review_donation_type = DonationReviewType.AUDIO.value
    list_display = (
        "short_id_display",
        "owner_link",
        "status_badge",
        "type_of_text",
        "dialect",
        "character_length",
        "duration_bar",
        "review_progress",
        "reviewed_by",
        "created_at",
    )
    # See HandwrittenSubmissionAdmin: avoid FK lookups per row on the
    # changelist.
    list_select_related = ("owner", "reviewed_by")
    list_filter = (
        ("status", ChoicesDropdownFilter),
        ("type_of_text", ChoicesDropdownFilter),
        ("dialect", ChoicesDropdownFilter),
        "is_digital",
        ("character_length", RangeNumericFilter),
        "created_at",
    )
    autocomplete_fields = ("reviewed_by",)
    search_fields = ("id", "owner__email", "owner__username", "digital_text")
    ordering = ("-created_at",)
    readonly_fields = (
        "id",
        "owner",
        "owner_ip_hash",
        "character_length",
        "awarded_points",
        "review_count",
        "review_answer_tallies",
        "created_at",
        "updated_at",
        "audio_player",
        "source_text_file_link",
    )
    list_per_page = 25
    actions = [
        "approve_submissions",
        "reject_submissions",
        "reassign_to_me",
    ]

    fieldsets = (
        (
            _("Review"),
            {
                "fields": (
                    "id",
                    "owner",
                    "status",
                    "rejection_reason",
                    "reviewed_by",
                    "awarded_points",
                    "created_at",
                    "updated_at",
                    "audio_player",
                    "type_of_text",
                    "digital_text",
                    "source_digital_text",
                    "character_length",
                    "audio_duration",
                ),
            },
        ),
        (
            _("Self-text source (when donor supplied their own)"),
            {
                "fields": (
                    "dialect",
                    "is_digital",
                    "source_text_file_link",
                ),
            },
        ),
    )

    @display(description=_("ID"))
    def short_id_display(self, obj):
        return _short(obj.id)

    @display(description=_("Owner"))
    def owner_link(self, obj):
        return _owner_display(obj)

    @display(
        description=_("Status"),
        ordering="status",
        label=SUBMISSION_STATUS_LABELS,
    )
    def status_badge(self, obj):
        return obj.status

    @display(description=_("Duration"))
    def duration_bar(self, obj):
        if obj.audio_duration is None:
            return "-"
        mins, secs = divmod(obj.audio_duration, 60)
        # Cap visual at 10 minutes for a stable reference; longer audios
        # render full-bar with the label still showing the real value.
        max_seconds = 600
        pct = max(2, min(100, int((obj.audio_duration / max_seconds) * 100)))
        return format_html(
            '<div style="display:flex;align-items:center;gap:8px;">'
            '<div class="vezilka-progress"><span style="width:{}%;"></span></div>'
            '<span class="tabular-nums" style="font-size:12px;">{}m {}s</span>'
            "</div>",
            pct,
            mins,
            secs,
        )

    @display(description=_("Audio"))
    def audio_player(self, obj):
        if not obj.audio_file:
            return "-"
        return format_html(
            '<audio controls style="width:100%;max-width:480px;"><source src="{}"></audio>',
            admin_media_url(obj.audio_file.name),
        )

    @display(description=_("Source text file"))
    def source_text_file_link(self, obj):
        if not obj.source_text_file:
            return "-"
        url = admin_media_url(obj.source_text_file.name)
        name = obj.source_text_file.name.rsplit("/", 1)[-1]
        if name.lower().endswith((".png", ".jpg", ".jpeg")):
            return format_html(
                '<a href="{}" target="_blank" rel="noopener">'
                '<img src="{}" style="max-height:200px;max-width:300px;border-radius:6px;" />'
                "<br/>{}</a>",
                url,
                url,
                name,
            )
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">{}</a>', url, name
        )

    @action(description=_("Approve selected submissions"), icon="check_circle")
    def approve_submissions(self, request, queryset):
        updated = 0
        for submission in queryset.exclude(status=SubmissionStatus.ACCEPTED):
            previous_status = submission.status
            submission.status = SubmissionStatus.ACCEPTED
            submission.reviewed_by = request.user
            submission.save(
                update_fields=["status", "reviewed_by", "updated_at"]
            )
            sync_audio_submission_points(submission)
            _audit_donation_status_change(
                request=request,
                submission=submission,
                modality=DonationModality.AUDIO,
                previous_status=previous_status,
            )
            updated += 1
        self.message_user(
            request, _(f"{updated} submission(s) approved."), messages.SUCCESS
        )

    @action(description=_("Reject selected submissions"), icon="cancel")
    def reject_submissions(self, request, queryset):
        updated = 0
        for submission in queryset.exclude(status=SubmissionStatus.REJECTED):
            previous_status = submission.status
            submission.status = SubmissionStatus.REJECTED
            submission.reviewed_by = request.user
            submission.save(
                update_fields=["status", "reviewed_by", "updated_at"]
            )
            sync_audio_submission_points(submission)
            _audit_donation_status_change(
                request=request,
                submission=submission,
                modality=DonationModality.AUDIO,
                previous_status=previous_status,
            )
            updated += 1
        self.message_user(
            request, _(f"{updated} submission(s) rejected."), messages.SUCCESS
        )

    @action(description=_("Reassign to me"), icon="person_pin")
    def reassign_to_me(self, request, queryset):
        updated = queryset.update(reviewed_by=request.user)
        self.message_user(
            request, _(f"{updated} submission(s) reassigned to you."), messages.SUCCESS
        )

    def save_model(self, request, obj, form, change):
        previous_owner_id = None
        previous_status = None
        if change and obj.pk:
            previous_row = (
                AudioSubmission.objects.filter(pk=obj.pk)
                .values("owner_id", "status")
                .first()
            )
            if previous_row:
                previous_owner_id = previous_row["owner_id"]
                previous_status = previous_row["status"]
        super().save_model(request, obj, form, change)
        sync_audio_submission_points(obj, previous_owner_id=previous_owner_id)
        if previous_status is not None:
            _audit_donation_status_change(
                request=request,
                submission=obj,
                modality=DonationModality.AUDIO,
                previous_status=previous_status,
            )


# ---------------------------------------------------------------------------
# OCRSubmission - newly registered
# ---------------------------------------------------------------------------


@admin.register(OCRSubmission)
class OCRSubmissionAdmin(ModelAdmin):
    list_display = (
        "short_id_display",
        "owner_link",
        "status_badge",
        "progress_bar",
        "page_count",
        "awarded_points",
        "email_indicator",
        "created_at",
    )
    # Join `owner` for the `owner_link` column.
    list_select_related = ("owner",)
    list_filter = (
        ("status", ChoicesDropdownFilter),
        ("page_count", RangeNumericFilter),
        "created_at",
        "completion_email_sent_at",
    )
    search_fields = (
        "id",
        "owner__email",
        "owner__username",
        "celery_task_id",
        "notification_email",
    )
    autocomplete_fields = ("owner",)
    ordering = ("-created_at",)
    readonly_fields = (
        "id",
        "owner",
        "status",
        "notification_email",
        "page_count",
        "processed_page_count",
        "completed_batch_count",
        "total_batch_count",
        "awarded_points",
        "celery_task_id",
        "owner_token_indicator",
        "completion_email_sent_at",
        "completed_at",
        "created_at",
        "updated_at",
        "preview_pdf_inline",
        "ocr_json_view",
    )
    list_per_page = 25
    actions = [
        "cancel_processing",
        "resend_completion_email",
        "mark_as_failed",
    ]

    fieldsets = (
        (
            _("Pipeline"),
            {
                "fields": (
                    "id",
                    "owner",
                    "status",
                    "page_count",
                    "processed_page_count",
                    "completed_batch_count",
                    "total_batch_count",
                    "awarded_points",
                    "celery_task_id",
                    "owner_token_indicator",
                ),
            },
        ),
        (
            _("Output"),
            {
                "fields": (
                    "preview_pdf_inline",
                    "ocr_json_view",
                ),
            },
        ),
        (
            _("Notification"),
            {
                "fields": (
                    "notification_email",
                    "completion_email_sent_at",
                ),
            },
        ),
        (
            _("Timestamps"),
            {
                "fields": (
                    "completed_at",
                    "created_at",
                    "updated_at",
                ),
            },
        ),
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    @display(description=_("ID"))
    def short_id_display(self, obj):
        return _short(obj.id)

    @display(description=_("Owner"))
    def owner_link(self, obj):
        return _owner_display(obj)

    @display(
        description=_("Status"),
        ordering="status",
        label=OCR_STATUS_LABELS,
    )
    def status_badge(self, obj):
        return obj.status

    @display(description=_("Progress"))
    def progress_bar(self, obj):
        total = obj.total_batch_count or 1
        pct = max(0, min(100, int((obj.completed_batch_count / total) * 100)))
        return format_html(
            '<div style="display:flex;align-items:center;gap:8px;">'
            '<div class="vezilka-progress"><span style="width:{}%;"></span></div>'
            '<span class="tabular-nums" style="font-size:12px;">{}/{}</span>'
            "</div>",
            pct,
            obj.completed_batch_count,
            total,
        )

    @display(description=_("Email"))
    def email_indicator(self, obj):
        if not obj.notification_email:
            return mark_safe('<span style="opacity:0.45;">-</span>')
        if obj.completion_email_sent_at:
            return mark_safe(
                '<span class="vezilka-pill" style="background:#d1fae5;color:#065f46;">'
                '<span class="material-symbols-outlined">mark_email_read</span> sent</span>'
            )
        return mark_safe(
            '<span class="vezilka-pill" style="background:#fef3c7;color:#92400e;">'
            '<span class="material-symbols-outlined">schedule_send</span> pending</span>'
        )

    @display(description=_("Owner token"))
    def owner_token_indicator(self, obj):
        if obj.owner_token:
            return mark_safe(
                '<span class="vezilka-pill" style="background:#fef3c7;color:#92400e;">'
                '<span class="material-symbols-outlined">key</span> anonymous token present</span>'
            )
        return "-"

    @display(description=_("Preview PDF"))
    def preview_pdf_inline(self, obj):
        if not obj.preview_pdf:
            return "-"
        return format_html(
            '<iframe src="{}" style="width:100%;max-width:720px;height:600px;border:1px solid #e5e7eb;border-radius:8px;"></iframe><br/>'
            '<a href="{}" target="_blank" rel="noopener">open in new tab</a>',
            admin_media_url(obj.preview_pdf.name),
            admin_media_url(obj.preview_pdf.name),
        )

    @display(description=_("OCR JSON"))
    def ocr_json_view(self, obj):
        payload = obj.effective_json
        if not payload:
            return "-"
        try:
            pretty = json.dumps(
                payload, indent=2, ensure_ascii=False, sort_keys=True
            )
        except (TypeError, ValueError):
            pretty = str(payload)
        if len(pretty) > 8000:
            pretty = pretty[:8000] + "\n... [truncated, view full via /api]"
        return format_html(
            '<details><summary style="cursor:pointer;font-weight:600;">expand JSON</summary>'
            '<pre style="margin-top:8px;max-height:480px;overflow:auto;background:#0f0c0a;color:#f5f0e8;'
            'padding:12px;border-radius:8px;font-size:12px;">{}</pre></details>',
            pretty,
        )

    @action(
        description=_("Cancel processing (revoke celery task)"),
        icon="cancel",
    )
    def cancel_processing(self, request, queryset):
        from vezilka_data_donations.celery import app as celery_app

        cancelled = 0
        for submission in queryset.filter(
            status=OCRSubmissionStatus.PROCESSING
        ):
            if submission.celery_task_id:
                try:
                    celery_app.control.revoke(
                        submission.celery_task_id, terminate=True
                    )
                except Exception:
                    logger.exception(
                        "Failed to revoke celery task %s for OCR %s",
                        submission.celery_task_id,
                        submission.id,
                    )
            submission.status = OCRSubmissionStatus.CANCELLED
            submission.save(update_fields=["status", "updated_at"])
            # #87 - mirror the `ocr.cancelled` event the public API emits
            # (donations/views_ocr.py:425). Same shape, source-tagged
            # `via: django_admin` for forensics.
            audit.log(
                "ocr.cancelled",
                request=request,
                target=submission,
                metadata={
                    "submission_id": str(submission.id),
                    "celery_task_id": submission.celery_task_id,
                    "via": "django_admin",
                },
            )
            cancelled += 1
        self.message_user(
            request,
            _(f"{cancelled} OCR submission(s) cancelled."),
            messages.SUCCESS,
        )

    @action(
        description=_("Resend completion email"),
        icon="forward_to_inbox",
    )
    def resend_completion_email(self, request, queryset):
        from .tasks import _queue_ocr_completion_email_once

        resent = 0
        skipped = 0
        for submission in queryset.filter(
            status=OCRSubmissionStatus.COMPLETED
        ):
            if not submission.notification_email:
                skipped += 1
                continue
            OCRSubmission.objects.filter(id=submission.id).update(
                completion_email_sent_at=None
            )
            _queue_ocr_completion_email_once(submission.id)
            resent += 1
        if resent:
            self.message_user(
                request,
                _(f"Queued completion email for {resent} submission(s)."),
                messages.SUCCESS,
            )
        if skipped:
            self.message_user(
                request,
                _(f"{skipped} submission(s) skipped (no notification email)."),
                messages.WARNING,
            )

    @action(description=_("Mark as failed"), icon="error")
    def mark_as_failed(self, request, queryset):
        # #87 - iterate (instead of bulk update) so we can emit an
        # `ocr.failed` event per flipped row, mirroring the event the
        # OCR pipeline raises on its own exception path
        # (donations/tasks.py:382). bulk-update kept the SQL fast but
        # left the audit log silent on the manual-fail path.
        targets = list(queryset.exclude(status=OCRSubmissionStatus.FAILED))
        for submission in targets:
            submission.status = OCRSubmissionStatus.FAILED
            submission.updated_at = timezone.now()
            submission.save(update_fields=["status", "updated_at"])
            audit.log(
                "ocr.failed",
                request=request,
                target=submission,
                metadata={
                    "submission_id": str(submission.id),
                    "celery_task_id": submission.celery_task_id,
                    "via": "django_admin",
                },
            )
        self.message_user(
            request,
            _(f"{len(targets)} OCR submission(s) marked as failed."),
            messages.SUCCESS,
        )


# ---------------------------------------------------------------------------
# RawTextDonation - drag-and-drop file donations, no OCR pipeline
# ---------------------------------------------------------------------------


class RawTextDonationFileInline(TabularInline):
    model = RawTextDonationFile
    extra = 0
    fields = ("position", "original_filename", "mime_type", "size_bytes", "file_link", "status", "file_review_progress")
    readonly_fields = ("position", "original_filename", "mime_type", "size_bytes", "file_link", "status", "file_review_progress")
    can_delete = False
    ordering = ("position",)

    @display(description=_("File"))
    def file_link(self, obj):
        if not obj.file:
            return "-"
        url = admin_media_url(obj.file.name)
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">{}</a>',
            url,
            obj.original_filename or obj.file.name,
        )

    @display(description=_("Review"))
    def file_review_progress(self, obj):
        total = obj.review_count or 0
        if total == 0:
            return "-"
        tally = obj.review_answer_tallies or {}
        parts = [
            f"{qid} {tally.get(qid, 0)}/{CATEGORY_PASS}"
            f"{' ✓' if tally.get(qid, 0) >= CATEGORY_PASS else ''}"
            for qid in (preferred_for(DonationReviewType.RAW_TEXT.value) or tally)
        ]
        return format_html("{} rev · {}", total, " · ".join(parts))

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(RawTextDonation)
class RawTextDonationAdmin(ModelAdmin):
    list_display = (
        "short_id_display",
        "owner_link",
        "status_badge",
        "file_count",
        "total_size_display",
        "awarded_points",
        "review_progress",
        "reviewed_by",
        "created_at",
    )
    list_select_related = ("owner", "reviewed_by")
    list_filter = (
        ("status", ChoicesDropdownFilter),
        "created_at",
    )
    readonly_fields = (
        "id",
        "owner",
        "owner_token",
        "owner_ip_hash",
        "awarded_points",
        # Derived rollup of the per-document statuses - set via the actions
        # below (which cascade to files), never edited directly.
        "status",
        "created_at",
        "updated_at",
    )
    actions = ["approve_donations", "reject_donations", "reassign_to_me"]
    fieldsets = (
        (
            _("Review"),
            {
                "fields": (
                    "status",
                    "rejection_reason",
                    "reviewed_by",
                    "awarded_points",
                )
            },
        ),
        (
            _("Donor"),
            {
                "fields": (
                    "owner",
                    "owner_token",
                    "owner_ip_hash",
                ),
                "classes": ("collapse",),
            },
        ),
        (
            _("Metadata"),
            {
                "fields": ("id", "created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )
    inlines = [RawTextDonationFileInline]
    ordering = ("-created_at",)
    list_per_page = 25

    @display(description=_("ID"))
    def short_id_display(self, obj):
        return _short(obj.id)

    @display(description=_("Donor"))
    def owner_link(self, obj):
        return _owner_display(obj)

    @display(
        description=_("Status"),
        ordering="status",
        label=SUBMISSION_STATUS_LABELS,
    )
    def status_badge(self, obj):
        return obj.status

    @display(description=_("Files"))
    def file_count(self, obj):
        return obj.files.count()

    @display(description=_("Community review"))
    def review_progress(self, obj):
        files = list(obj.files.all())
        if not files:
            return "-"
        counts = Counter(f.status for f in files)
        return format_html(
            "{} docs · {}✓ / {}✗ / {} pending",
            len(files),
            counts.get(SubmissionStatus.ACCEPTED, 0),
            counts.get(SubmissionStatus.REJECTED, 0),
            counts.get(SubmissionStatus.PENDING, 0),
        )

    @display(description=_("Total size"))
    def total_size_display(self, obj):
        total = sum(f.size_bytes for f in obj.files.all())
        mb = total / (1024 * 1024)
        if mb >= 1:
            return f"{mb:.1f} MB"
        return f"{total} B"

    def _cascade_status(self, request, queryset, new_status, verb):
        # Force EVERY document of the donation terminal, then let the rollup in
        # sync_raw_text_donation_points derive the donation status + donor points.
        # (Writing donation.status directly would be overwritten by the rollup.)
        updated = 0
        for donation in queryset.exclude(status=new_status):
            previous_status = donation.status
            donation.files.update(status=new_status)
            donation.reviewed_by = request.user
            donation.save(update_fields=["reviewed_by", "updated_at"])
            sync_raw_text_donation_points(donation)
            _audit_donation_status_change(
                request=request,
                submission=donation,
                modality="raw_text",
                previous_status=previous_status,
            )
            updated += 1
        self.message_user(
            request, _(f"{updated} donation(s) {verb}."), messages.SUCCESS
        )

    @action(description=_("Approve selected donations"), icon="check_circle")
    def approve_donations(self, request, queryset):
        self._cascade_status(request, queryset, SubmissionStatus.ACCEPTED, "approved")

    @action(description=_("Reject selected donations"), icon="cancel")
    def reject_donations(self, request, queryset):
        self._cascade_status(request, queryset, SubmissionStatus.REJECTED, "rejected")

    @action(description=_("Reassign to me"), icon="person_pin")
    def reassign_to_me(self, request, queryset):
        updated = queryset.update(reviewed_by=request.user)
        self.message_user(
            request, _(f"{updated} donation(s) reassigned to you."), messages.SUCCESS
        )

    def save_model(self, request, obj, form, change):
        previous_owner_id = None
        previous_status = None
        if change and obj.pk:
            previous_row = (
                RawTextDonation.objects.filter(pk=obj.pk)
                .values("owner_id", "status")
                .first()
            )
            if previous_row:
                previous_owner_id = previous_row["owner_id"]
                previous_status = previous_row["status"]
        super().save_model(request, obj, form, change)
        sync_raw_text_donation_points(obj, previous_owner_id=previous_owner_id)
        if previous_status is not None:
            _audit_donation_status_change(
                request=request,
                submission=obj,
                modality="raw_text",
                previous_status=previous_status,
            )

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.prefetch_related("files")


# ---------------------------------------------------------------------------
# ScannedTextDocument - admin-curated pool for the /check-text flow
# ---------------------------------------------------------------------------


SCANNED_DOC_STATUS_LABELS = {
    ScannedTextDocumentStatus.PROCESSING.value: "warning",
    ScannedTextDocumentStatus.READY.value: "success",
    ScannedTextDocumentStatus.ARCHIVED.value: "info",
    ScannedTextDocumentStatus.FAILED.value: "danger",
}


SCANNED_CHECK_STATUS_LABELS = {
    ScannedTextCheckStatus.ACTIVE.value: "warning",
    ScannedTextCheckStatus.SUBMITTED.value: "success",
    ScannedTextCheckStatus.EXPIRED.value: "info",
    ScannedTextCheckStatus.CANCELLED.value: "danger",
}


@admin.register(ScannedTextDocument)
class ScannedTextDocumentAdmin(ModelAdmin):
    list_display = (
        "short_id_display",
        "title",
        "status_badge",
        "page_count",
        "claimed_display",
        "verified_display",
        "created_by",
        "created_at",
    )
    list_select_related = ("created_by",)
    list_filter = (
        ("status", ChoicesDropdownFilter),
        "created_at",
    )
    readonly_fields = (
        "id",
        "page_count",
        "preprocessed_images",
        "claimed_page_indices",
        "verified_page_indices",
        "initial_ocr_json",
        "error_message",
        "created_by",
        "created_at",
        "updated_at",
    )
    fieldsets = (
        (
            _("Document"),
            {
                "fields": (
                    "title",
                    "source_file",
                    "status",
                )
            },
        ),
        (
            _("Pipeline state"),
            {
                "fields": (
                    "page_count",
                    "claimed_page_indices",
                    "verified_page_indices",
                    "error_message",
                ),
                "classes": ("collapse",),
            },
        ),
        (
            _("Pre-OCR data"),
            {
                "fields": (
                    "preprocessed_images",
                    "initial_ocr_json",
                ),
                "classes": ("collapse",),
            },
        ),
        (
            _("Metadata"),
            {
                "fields": ("id", "created_by", "created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )
    ordering = ("-created_at",)
    list_per_page = 25

    @display(description=_("ID"))
    def short_id_display(self, obj):
        return _short(obj.id)

    @display(
        description=_("Status"),
        ordering="status",
        label=SCANNED_DOC_STATUS_LABELS,
    )
    def status_badge(self, obj):
        return obj.status

    @display(description=_("Claimed"))
    def claimed_display(self, obj):
        return len(obj.claimed_page_indices or [])

    @display(description=_("Verified"))
    def verified_display(self, obj):
        verified = len(obj.verified_page_indices or [])
        if obj.page_count:
            return f"{verified} / {obj.page_count}"
        return verified

    def save_model(self, request, obj, form, change):
        creating = not change
        if creating and not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        # On first save, kick off the pre-OCR pipeline. On subsequent
        # edits the status is admin-controlled (e.g. archive) and we
        # don't re-trigger Tesseract.
        if creating:
            from .tasks import prepare_scanned_text_document

            # Enqueue only AFTER the admin's atomic transaction commits.
            # Django wraps changeform_view in transaction.atomic(), so a
            # bare .delay() here races the worker against the commit - the
            # task can dequeue and hit DoesNotExist before the row is
            # visible, flip it to FAILED, and only recover on the 10s retry.
            document_id = str(obj.id)
            transaction.on_commit(
                lambda: prepare_scanned_text_document.delay(document_id)
            )
            self.message_user(
                request,
                _("Документот е поставен на обработка. Tesseract ќе започне наскоро."),
                level=messages.INFO,
            )


@admin.register(ScannedTextCheck)
class ScannedTextCheckAdmin(ModelAdmin):
    list_display = (
        "short_id_display",
        "document_link",
        "owner_link",
        "status_badge",
        "page_count_display",
        "awarded_points",
        "claimed_at",
        "submitted_at",
    )
    list_select_related = ("owner", "document")
    list_filter = (
        ("status", ChoicesDropdownFilter),
        "claimed_at",
    )
    readonly_fields = (
        "id",
        "document",
        "owner",
        "owner_token",
        "owner_ip_hash",
        "claimed_page_indices",
        "latest_ocr_json",
        "awarded_points",
        "claimed_at",
        "expires_at",
        "submitted_at",
        "updated_at",
    )
    fields = (
        "id",
        "document",
        "owner",
        "status",
        "claimed_page_indices",
        "awarded_points",
        "claimed_at",
        "expires_at",
        "submitted_at",
        "owner_token",
        "owner_ip_hash",
        "latest_ocr_json",
        "updated_at",
    )
    ordering = ("-claimed_at",)
    list_per_page = 25

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @display(description=_("ID"))
    def short_id_display(self, obj):
        return _short(obj.id)

    @display(description=_("Document"))
    def document_link(self, obj):
        if not obj.document_id:
            return "-"
        return format_html(
            '<a href="{}">{}</a>',
            reverse(
                "admin:donations_scannedtextdocument_change",
                args=[obj.document_id],
            ),
            obj.document.title or _short(obj.document_id),
        )

    @display(description=_("Donor"))
    def owner_link(self, obj):
        return _owner_display(obj)

    @display(
        description=_("Status"),
        ordering="status",
        label=SCANNED_CHECK_STATUS_LABELS,
    )
    def status_badge(self, obj):
        return obj.status

    @display(description=_("Pages"))
    def page_count_display(self, obj):
        return len(obj.claimed_page_indices or [])


# ---------------------------------------------------------------------------
# DonationReview (community review - read-only audit)
# ---------------------------------------------------------------------------

# donation_type → admin change-view route for the reviewed donation.
_REVIEW_TARGET_ROUTE = {
    DonationReviewType.AUDIO.value: "admin:donations_audiosubmission_change",
    DonationReviewType.HANDWRITTEN.value: "admin:donations_handwrittensubmission_change",
    DonationReviewType.RAW_TEXT.value: "admin:donations_rawtextdonation_change",
}

REVIEW_TYPE_LABELS = {
    DonationReviewType.AUDIO.value: "info",
    DonationReviewType.HANDWRITTEN.value: "info",
    DonationReviewType.RAW_TEXT.value: "info",
}


@admin.register(DonationReview)
class DonationReviewAdmin(ModelAdmin):
    """Read-only audit of community reviews. Reviews are created only via the
    majority-wins API (with IP / own / duplicate guards); the admin exists to
    inspect and, for superusers, delete a row to reverse abuse."""

    list_display = (
        "short_id_display",
        "type_badge",
        "donation_link",
        "reviewer_link",
        "awarded_points",
        "created_at",
    )
    list_filter = (
        ("donation_type", ChoicesDropdownFilter),
        "created_at",
    )
    search_fields = (
        "id",
        "donation_id",
        "reviewer__email",
        "reviewer__username",
    )
    list_select_related = ("reviewer",)
    ordering = ("-created_at",)
    list_per_page = 50
    readonly_fields = (
        "id",
        "donation_type",
        "donation_link",
        "reviewer",
        "reviewer_ip_hash",
        "answers_pretty",
        "awarded_points",
        "created_at",
    )
    fields = readonly_fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        # Superuser-only - to reverse an abusive review. Counters/points are not
        # auto-recalculated on delete; this is a rare manual remediation.
        return request.user.is_superuser

    @display(description=_("ID"))
    def short_id_display(self, obj):
        return _short(obj.id)

    @display(description=_("Type"), ordering="donation_type", label=REVIEW_TYPE_LABELS)
    def type_badge(self, obj):
        return obj.donation_type

    @display(description=_("Donation"))
    def donation_link(self, obj):
        route = _REVIEW_TARGET_ROUTE.get(obj.donation_type)
        if not route:
            return _short(obj.donation_id)
        return format_html(
            '<a href="{}" class="text-primary-600 hover:underline">{}</a>',
            reverse(route, args=[obj.donation_id]),
            _short(obj.donation_id),
        )

    @display(description=_("Reviewer"))
    def reviewer_link(self, obj):
        if obj.reviewer_id is None:
            return "-"
        label = (
            getattr(obj.reviewer, "email", None)
            or getattr(obj.reviewer, "username", None)
            or str(obj.reviewer_id)
        )
        return format_html(
            '<a href="{}" class="text-primary-600 hover:underline">{}</a>',
            reverse("admin:authorization_user_change", args=[obj.reviewer_id]),
            label,
        )

    @display(description=_("Answers"))
    def answers_pretty(self, obj):
        if not obj.answers:
            return "-"
        # answers is client-supplied JSON - format_html escapes it (no XSS).
        return format_html(
            "<pre style='white-space:pre-wrap;margin:0'>{}</pre>",
            json.dumps(obj.answers, ensure_ascii=False, indent=2),
        )


@admin.register(OcrServiceJob)
class OcrServiceJobAdmin(ModelAdmin):
    """Read-only operational view of jobs proxied to the GPU engine."""

    list_display = (
        "short_id_display",
        "document_name",
        "status_badge",
        "progress_display",
        "requester_display",
        "created_at",
        "updated_at",
    )
    list_filter = (
        ("status", ChoicesDropdownFilter),
        "created_at",
        "updated_at",
    )
    search_fields = (
        "id",
        "engine_job_id",
        "document_name",
        "requester_label",
    )
    ordering = ("-created_at",)
    readonly_fields = (
        "id",
        "engine_job_id",
        "status",
        "requester_label",
        "document_name",
        "page_count",
        "processed_page_count",
        "error_message",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @display(description=_("ID"))
    def short_id_display(self, obj):
        return _short(obj.id)

    @display(description=_("Status"), ordering="status", label=OCR_SERVICE_STATUS_LABELS)
    def status_badge(self, obj):
        return obj.status

    @display(description=_("Progress"))
    def progress_display(self, obj):
        return f"{obj.processed_page_count}/{obj.page_count or '?'}"

    @display(description=_("Requester"))
    def requester_display(self, obj):
        return (obj.requester_label or "-")[:12]


# --- Public donation API (AI crawlers + browser extension) -------------------
@admin.register(PublicApiKey)
class PublicApiKeyAdmin(ModelAdmin):
    """DB-issued crawler keys. Create a row with just a label; the raw secret is
    generated on save and shown ONCE in a message banner (never stored). Revoke
    by unticking `is_active`."""

    list_display = ("label", "key_prefix", "is_active", "created_at", "last_used_at")
    list_filter = ("is_active",)
    search_fields = ("label", "key_prefix")
    readonly_fields = (
        "key_prefix",
        "key_hash",
        "created_by",
        "created_at",
        "last_used_at",
    )
    fields = (
        "label",
        "is_active",
        "key_prefix",
        "key_hash",
        "created_by",
        "created_at",
        "last_used_at",
    )

    def save_model(self, request, obj, form, change):
        if not change and not obj.key_hash:
            raw_key = secrets.token_hex(32)
            obj.key_prefix = raw_key[:8]
            obj.key_hash = PublicApiKey.hash_key(raw_key)
            if request.user.is_authenticated:
                obj.created_by = request.user
            super().save_model(request, obj, form, change)
            messages.warning(
                request,
                _(
                    "API key for '%(label)s' — copy it now, it is shown only once: "
                    "%(key)s"
                )
                % {"label": obj.label, "key": raw_key},
            )
        else:
            super().save_model(request, obj, form, change)


@admin.register(PublicDonation)
class PublicDonationAdmin(ModelAdmin):
    """What the public API ingested, from students' agents and the browser extension.

    Not a review queue: moderation is automated (dedup + the Macedonian language gate
    decide status synchronously), so this exists to watch what arrived, spot a source
    that is feeding the corpus badly, and revoke the key behind it.
    """

    list_display = (
        "short_id_display",
        "content_type",
        "status",
        "source_domain",
        "attribution_display",
        "preview_display",
        "language_display",
        "awarded_points",
        "created_at",
    )
    list_filter = ("content_type", "status", "detected_language", "created_at")
    search_fields = (
        "source_url",
        "source_domain",
        "content_hash",
        "requester_label",
        "text_content",
    )
    list_select_related = ("owner", "api_key")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        # Rows arrive over the API and carry a content hash, detected language and
        # attribution computed at ingest. A hand-made one would have none of that.
        return False
    # Auto-accepted content; admins mostly view + can manually reject.
    readonly_fields = (
        "content_type",
        "content_hash",
        "source_url",
        "source_domain",
        "page_title",
        "page_language_asserted",
        "license",
        "retrieved_at",
        "detected_language",
        "language_confidence",
        "language_checked_at",
        "text_content",
        "character_length",
        "word_count",
        "media_url",
        "file",
        "mime_type",
        "size_bytes",
        "width",
        "height",
        "duration_seconds",
        "caption",
        "owner",
        "api_key",
        "requester_label",
        "owner_ip_hash",
        "user_agent",
        "awarded_points",
        "created_at",
        "updated_at",
    )

    @display(description=_("ID"))
    def short_id_display(self, obj):
        return _short(obj.id)

    @display(description=_("By"))
    def attribution_display(self, obj):
        if obj.owner_id:
            return f"user:{obj.owner}"
        if obj.requester_label:
            return f"key:{obj.requester_label}"
        # Anonymous donation is off (PUBLIC_DONATION_ALLOW_ANONYMOUS=False), so this
        # only appears on rows ingested before that changed.
        return "anon"

    @display(description=_("Preview"))
    def preview_display(self, obj):
        """First line of the donated text, so the list answers "what came in?" without
        opening every row. Media carries no text; show the caption or the asset name."""
        if obj.text_content:
            text = " ".join(obj.text_content.split())
            return f"{text[:80]}…" if len(text) > 80 else text
        if obj.caption:
            caption = " ".join(obj.caption.split())
            return f"{caption[:80]}…" if len(caption) > 80 else caption
        return (obj.media_url or "").rsplit("/", 1)[-1][:80] or "—"

    @display(description=_("Lang"))
    def language_display(self, obj):
        """Detected language plus confidence. Text is gated on this, so a run of
        low-confidence `mk` rows is the signal that a source is drifting off-language."""
        if not obj.detected_language:
            return "—"
        if obj.language_confidence is None:
            return obj.detected_language
        return f"{obj.detected_language} {obj.language_confidence:.2f}"
