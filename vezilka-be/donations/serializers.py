from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse
from rest_framework import serializers

from .audio_duration import compute_audio_duration_seconds
from .choices import HandwrittenTextOrigin, OCRSubmissionStatus, SubmissionStatus
from .models import (
    AvailableText,
    HandwrittenSubmission,
    HandwrittenSubmissionImage,
    AudioSubmission,
    OCRSubmission,
    RawTextDonation,
    RawTextDonationFile,
    ScannedTextCheck,
)

# Macedonian error string surfaced when a donor tries to re-donate a text
# they've already donated in the same modality. Used by both
# HandwrittenSubmissionSerializer and AudioSubmissionSerializer (#85).
DUPLICATE_DONATION_ERROR = (
    "Веќе сте поднеле донација за овој текст. Изберете нов текст."
)


def _check_no_duplicate_active_submission(serializer, data):
    """Enforce: at most one active (PENDING | ACCEPTED) submission per
    (authenticated owner, source_digital_text) per modality (#85).
    Mirrors the partial UniqueConstraint on the model - runs first so the
    donor sees a clean 400 with a Macedonian message instead of a 500 on
    IntegrityError. Anonymous donors and self-text (USER-type) submissions
    are not constrained."""
    request = serializer.context.get("request")
    owner = getattr(request, "user", None) if request else None
    source_text = data.get("source_digital_text")
    if (
        owner is not None
        and getattr(owner, "is_authenticated", False)
        and source_text is not None
    ):
        existing = serializer.Meta.model.objects.filter(
            owner=owner,
            source_digital_text=source_text,
            status__in=[SubmissionStatus.PENDING, SubmissionStatus.ACCEPTED],
        )
        if serializer.instance is not None:
            existing = existing.exclude(pk=serializer.instance.pk)
        if existing.exists():
            raise serializers.ValidationError(
                {"source_digital_text": DUPLICATE_DONATION_ERROR}
            )
from .upload_limits import (
    probe_source_text_file,
    reconcile_is_digital,
    validate_audio_upload,
    validate_handwriting_upload_limits,
)

User = get_user_model()


class UserLeaderboardSerializer(serializers.ModelSerializer):
    avatar_url = serializers.SerializerMethodField()

    def get_avatar_url(self, obj):
        from authorization.serializers import avatar_url_for

        return avatar_url_for(obj, self.context.get("request"))

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "audio_points",
            "handwritten_points",
            "ocr_points",
            "scanned_text_points",
            "raw_text_points",
            "total_points",
            "leaderboard_points",
            "avatar_url",
        ]
        read_only_fields = fields


class AvailableTextSerializer(serializers.ModelSerializer):
    class Meta:
        model = AvailableText
        fields = [
            "id",
            "character_length",
            "digital_text",
            "dialect",
            "source_book",
        ]
        read_only_fields = fields


class HandwrittenSubmissionSerializer(serializers.ModelSerializer):
    image_files = serializers.ListField(
        child=serializers.ImageField(),
        write_only=True,
        required=False,
        allow_empty=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if (
            hasattr(self, "initial_data")
            and self.initial_data.get("type_of_text") == HandwrittenTextOrigin.SYSTEM
        ):
            self.fields["digital_text"].read_only = True

    def validate(self, data):
        if data.get("type_of_text") == HandwrittenTextOrigin.SYSTEM:
            if not data.get("source_digital_text"):
                raise serializers.ValidationError(
                    "source_digital_text is required when using system text"
                )
            data["digital_text"] = data["source_digital_text"].digital_text
        elif data.get("type_of_text") == HandwrittenTextOrigin.USER:
            # Self-text mode: donor must supply EITHER typed text or an
            # uploaded source-text file. Empty digital_text is fine when
            # a file is attached - the file IS the source.
            if not data.get("digital_text") and not data.get("source_text_file"):
                raise serializers.ValidationError(
                    "digital_text or source_text_file is required when "
                    "providing your own text"
                )
            data.setdefault("digital_text", "")
            if data.get("digital_text") is None:
                data["digital_text"] = ""
        _check_no_duplicate_active_submission(self, data)
        if not data.get("image_file") and not data.get("image_files"):
            raise serializers.ValidationError({"image_file": "This field is required."})
        image_files = data.get("image_files") or [data["image_file"]]
        validate_handwriting_upload_limits(image_files)

        # #89 - capture content_type from the in-flight UploadedFile so
        # the view-side audit can record the donor-asserted MIME. Reading
        # it post-save off the FieldFile descriptor returns None (FieldFile
        # has no content_type), so every `donation.uploaded` event had
        # `metadata.mime=null` for every donation. Stash and read in
        # `_audit_submission_created` via the optional `serializer` arg.
        first_image = image_files[0]
        self._audit_mime = getattr(first_image, "content_type", None)
        try:
            self._audit_size_bytes = getattr(first_image, "size", None)
        except (OSError, ValueError):
            self._audit_size_bytes = None

        # Hybrid is_digital: donor asserts in the overlay, server probes
        # the uploaded file and overrides if they disagree.
        source_text_file = data.get("source_text_file")
        if source_text_file is not None:
            probe = probe_source_text_file(source_text_file)
            final, override_info = reconcile_is_digital(
                data.get("is_digital"),
                probe["is_digital"],
                submission_kind="handwritten",
            )
            data["is_digital"] = final
            # Stash for the view to read post-save and emit an audit event
            # with full request context. Cleared on each validate() call.
            self._is_digital_override_info = override_info
            # Server-authoritative page count (drives the per-page reward);
            # passed to save() by the view so a donor can't spoof it.
            self._source_text_file_page_count = probe["page_count"]
        else:
            data["is_digital"] = None
            self._is_digital_override_info = None
            self._source_text_file_page_count = None
        return data

    def create(self, validated_data):
        image_files = validated_data.pop("image_files", [])
        if image_files:
            validated_data["image_file"] = image_files[0]
        else:
            image_files = [validated_data["image_file"]]

        with transaction.atomic():
            submission = HandwrittenSubmission.objects.create(**validated_data)
            # The first uploaded file is already persisted by HandwrittenSubmission.image_file.
            # Reusing the same TemporaryUploadedFile object again can fail because the temp file
            # may have been moved during the first save. Reuse stored path for position 0.
            image_rows = [
                HandwrittenSubmissionImage(
                    submission=submission,
                    image_file=submission.image_file.name,
                    position=0,
                )
            ]
            image_rows.extend(
                HandwrittenSubmissionImage(
                    submission=submission,
                    image_file=image_file,
                    position=index,
                )
                for index, image_file in enumerate(image_files[1:], start=1)
            )
            HandwrittenSubmissionImage.objects.bulk_create(image_rows)
        return submission

    def to_representation(self, instance):
        data = super().to_representation(instance)
        image_urls = [image.image_file.url for image in instance.images.all()]
        if not image_urls and instance.image_file:
            image_urls = [instance.image_file.url]
        data["image_files"] = image_urls
        data["image_count"] = len(image_urls)
        # IDs of the child image rows so the /profile details overlay
        # can fetch each image through the owner-gated endpoint. URLs
        # in `image_files` point at /media/ which is 404'd by nginx -
        # see OwnerHandwrittenSubmissionImageView.
        data["images"] = [
            {"id": image.id, "position": image.position}
            for image in instance.images.all()
        ]
        return data

    class Meta:
        model = HandwrittenSubmission
        fields = [
            "id",
            "owner",
            "image_file",
            "image_files",
            "type_of_text",
            "digital_text",
            "source_digital_text",
            "source_text_file",
            "dialect",
            "is_digital",
            "character_length",
            "status",
            # Read-only display fields the /profile details overlay needs:
            # the audio/handwritten feed reused this create serializer and
            # silently dropped these, so the overlay rendered blank.
            "awarded_points",
            "rejection_reason",
            "created_at",
        ]
        extra_kwargs = {
            "image_file": {"required": False},
            "digital_text": {"allow_blank": True, "required": False},
        }
        read_only_fields = [
            "id",
            "owner",
            "character_length",
            "status",
            "awarded_points",
            "rejection_reason",
            "created_at",
        ]


class AudioSubmissionSerializer(serializers.ModelSerializer):
    def validate(self, data):
        # #88 - full audio gate (size + extension + MIME allowlist) is
        # in validate() instead of a per-field validate_audio_file so a
        # JSON POST with `audio_file: null` (or no field at all) doesn't
        # silently fall through with no checks. validate_audio_upload
        # raises ValidationError({"audio_file": ...}) if the file is
        # missing, oversized, or outside the audio MIME/extension
        # allowlist. Pre-#88 there was no MIME / extension check at
        # all - arbitrary binary blobs could be parked in the audio
        # bucket as low-cost storage abuse.
        validate_audio_upload(data.get("audio_file"))

        if data.get("type_of_text") == HandwrittenTextOrigin.SYSTEM:
            if not data.get("source_digital_text"):
                raise serializers.ValidationError(
                    "source_digital_text is required when using system text"
                )
            data["digital_text"] = data["source_digital_text"].digital_text
        elif data.get("type_of_text") == HandwrittenTextOrigin.USER:
            # Self-text mode: donor must supply EITHER typed text or an
            # uploaded source-text file. Empty digital_text is fine when
            # a file is attached - the file IS the source.
            if not data.get("digital_text") and not data.get("source_text_file"):
                raise serializers.ValidationError(
                    "digital_text or source_text_file is required when "
                    "providing your own text"
                )
            data.setdefault("digital_text", "")
            if data.get("digital_text") is None:
                data["digital_text"] = ""
        _check_no_duplicate_active_submission(self, data)

        # #89 - see HandwrittenSubmissionSerializer.validate. Same fix:
        # capture mime + size from the in-flight UploadedFile (audio_file)
        # so audit metadata isn't permanently None.
        audio_file = data.get("audio_file")
        if audio_file is not None:
            self._audit_mime = getattr(audio_file, "content_type", None)
            try:
                self._audit_size_bytes = getattr(audio_file, "size", None)
            except (OSError, ValueError):
                self._audit_size_bytes = None
        else:
            self._audit_mime = None
            self._audit_size_bytes = None

        source_text_file = data.get("source_text_file")
        if source_text_file is not None:
            probe = probe_source_text_file(source_text_file)
            final, override_info = reconcile_is_digital(
                data.get("is_digital"),
                probe["is_digital"],
                submission_kind="audio",
            )
            data["is_digital"] = final
            self._is_digital_override_info = override_info
            # Server-authoritative page count (drives the per-page reward);
            # passed to save() by the view so a donor can't spoof it.
            self._source_text_file_page_count = probe["page_count"]
        else:
            data["is_digital"] = None
            self._is_digital_override_info = None
            self._source_text_file_page_count = None
        return data

    def create(self, validated_data):
        submission = super().create(validated_data)
        # audio_duration is server-owned (read-only to the client): probe the
        # stored file and stamp it. Best-effort - a duration is a display +
        # dashboard stat ("total hours donated"), never a reason to fail a
        # donation. .path can raise for non-filesystem storage; treated as
        # "unknown". See donations/audio_duration.py.
        try:
            duration = compute_audio_duration_seconds(submission.audio_file.path)
        except (NotImplementedError, ValueError, OSError):
            duration = None
        if duration is not None:
            submission.audio_duration = duration
            submission.save(update_fields=["audio_duration"])
        return submission

    class Meta:
        model = AudioSubmission
        fields = [
            "id",
            "owner",
            "audio_file",
            "audio_duration",
            "type_of_text",
            "digital_text",
            "source_digital_text",
            "source_text_file",
            "dialect",
            "is_digital",
            "character_length",
            "status",
            # Read-only display fields the /profile details overlay needs.
            "awarded_points",
            "rejection_reason",
            "created_at",
        ]
        extra_kwargs = {
            "digital_text": {"allow_blank": True, "required": False},
        }
        read_only_fields = [
            "id",
            "owner",
            "character_length",
            "status",
            # audio_duration is computed server-side in create() - a client
            # must not be able to assert it.
            "audio_duration",
            "awarded_points",
            "rejection_reason",
            "created_at",
        ]


class AvailableTextAdminSerializer(serializers.ModelSerializer):
    class Meta:
        model = AvailableText
        fields = "__all__"


class HandwrittenSubmissionAdminSerializer(serializers.ModelSerializer):
    class Meta:
        model = HandwrittenSubmission
        fields = "__all__"


class AudioSubmissionAdminSerializer(serializers.ModelSerializer):
    class Meta:
        model = AudioSubmission
        fields = "__all__"


class OCRSubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = OCRSubmission
        fields = [
            "id",
            "owner",
            "status",
            "preview_pdf",
            "page_count",
            "ocr_complete",
            "effective_json",
        ]
        read_only_fields = [
            "id",
            "owner",
            "status",
            "preview_pdf",
            "page_count",
            "ocr_complete",
            "initial_ocr_json",
        ]


class OCRSubmissionUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = OCRSubmission
        fields = ["latest_ocr_json"]


class OCRSubmissionAdminSerializer(serializers.ModelSerializer):
    """#110 - explicit allowlist; do NOT switch back to `fields = "__all__"`.

    The OCR model carries `owner_token` (the anonymous-ownership bearer
    credential, `secrets.token_hex(32)`) and `notification_email`. With
    `__all__` every staff user reading this surface would pick up the
    owner_tokens for every in-flight anonymous OCR job → full takeover
    of every anonymous submission. The token is never echoed elsewhere
    (only returned once in the X-OCR-Submission-Token response header at
    create time), and staff don't need it for review. notification_email
    is excluded by default because admin review doesn't require it; flip
    to a separate `OCRSubmissionAdminWithEmailSerializer` if a specific
    consumer ever does.
    """

    class Meta:
        model = OCRSubmission
        fields = [
            "id",
            "owner",
            "status",
            "preview_pdf",
            "preprocessed_images",
            "initial_ocr_json",
            "latest_ocr_json",
            "page_count",
            "processed_page_count",
            "completed_batch_count",
            "total_batch_count",
            "awarded_points",
            "celery_task_id",
            "completion_email_sent_at",
            "completed_at",
            "created_at",
            "updated_at",
        ]


class OCRSubmissionProfileSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()
    is_download_available = serializers.SerializerMethodField()
    expires_at = serializers.SerializerMethodField()
    edit_expires_at = serializers.SerializerMethodField()
    is_edit_available = serializers.SerializerMethodField()
    can_resume = serializers.SerializerMethodField()
    file_name = serializers.SerializerMethodField()

    class Meta:
        model = OCRSubmission
        fields = [
            "id",
            "status",
            "created_at",
            "completed_at",
            "page_count",
            "document_name",
            "download_url",
            "is_download_available",
            "expires_at",
            "edit_expires_at",
            "is_edit_available",
            "can_resume",
            "file_name",
        ]
        read_only_fields = fields

    def get_download_url(self, obj):
        return reverse("ocr-download", kwargs={"job_id": obj.id})

    def get_is_download_available(self, obj):
        return obj.is_download_available

    def get_expires_at(self, obj):
        expires_at = obj.download_expires_at
        return expires_at.isoformat() if expires_at else None

    def get_edit_expires_at(self, obj):
        expires_at = obj.draft_edit_expires_at
        return expires_at.isoformat() if expires_at else None

    def get_is_edit_available(self, obj):
        return obj.is_draft_edit_available

    def get_can_resume(self, obj):
        return (
            obj.status in OCRSubmission.DRAFT_EDITABLE_STATUSES
            and obj.is_draft_edit_available
        )

    def get_file_name(self, obj):
        return "searchable.pdf" if obj.status == OCRSubmissionStatus.COMPLETED else None


class RawTextDonationFileProfileSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = RawTextDonationFile
        fields = [
            "id",
            "original_filename",
            "mime_type",
            "size_bytes",
            "position",
            "download_url",
        ]
        read_only_fields = fields

    def get_download_url(self, obj):
        return reverse(
            "raw-text-file",
            kwargs={
                "donation_id": obj.donation_id,
                "file_id": obj.id,
            },
        )


class RawTextDonationProfileSerializer(serializers.ModelSerializer):
    file_count = serializers.SerializerMethodField()
    total_size_bytes = serializers.SerializerMethodField()
    files = RawTextDonationFileProfileSerializer(many=True, read_only=True)

    class Meta:
        model = RawTextDonation
        fields = [
            "id",
            "status",
            "awarded_points",
            "rejection_reason",
            "file_count",
            "total_size_bytes",
            "files",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_file_count(self, obj):
        return obj.files.count()

    def get_total_size_bytes(self, obj):
        return sum(f.size_bytes for f in obj.files.all())


class ScannedTextCheckProfileSerializer(serializers.ModelSerializer):
    document_title = serializers.SerializerMethodField()
    page_count = serializers.SerializerMethodField()

    class Meta:
        model = ScannedTextCheck
        fields = [
            "id",
            "document_title",
            "status",
            "page_count",
            "claimed_page_indices",
            "awarded_points",
            "claimed_at",
            "submitted_at",
            "expires_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_document_title(self, obj):
        return obj.document.title if obj.document_id else None

    def get_page_count(self, obj):
        return len(obj.claimed_page_indices or [])
