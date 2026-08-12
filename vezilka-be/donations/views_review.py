"""Community donation review endpoints: the scheduler-fed `next` unit, the
review submit (per-question decision), and review-scoped media serving so an
eligible reviewer can view another user's audio / images / document.

The review unit is the whole submission for audio/handwritten and a single
document (RawTextDonationFile) for raw_text - so a reviewer is handed one
document at a time, not a whole multi-file donation."""

import os

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

import audit

from .choices import DonationReviewType
from .models import (
    AudioSubmission,
    HandwrittenSubmission,
    RawTextDonation,
)
from .protected_media import serve_protected_media
from .review_questions import pii_question_applies
from .reviews import (
    ReviewError,
    can_review_view,
    next_for_review,
    reviewer_ip_hash_from_request,
    submit_review,
)
from .throttles import ReviewSubmitThrottle
from .upload_limits import raw_text_filename_is_word


def _source_text(submission):
    """The text a donor's audio/handwriting is measured against - the system
    AvailableText if one was used, else the donor's own provided text."""
    src = getattr(submission, "source_digital_text", None)
    if src is not None:
        return {"text": src.digital_text, "source_book": src.source_book}
    return {"text": submission.digital_text, "source_book": None}


def _source_file(submission, url):
    """When the donor self-sourced via an uploaded file (source_text_file), expose
    it for review. Anonymized like raw-text: extension only, never the real
    filename. Returns {} when there's no source file."""
    f = getattr(submission, "source_text_file", None)
    if not f:
        return {}
    return {
        "source_file": {
            "extension": os.path.splitext(f.name or "")[1].lower(),
            "url": url,
        }
    }


def _serialize_for_review(donation_type, subject):
    """Reviewer-facing payload for one review unit. Donor identity is omitted to
    reduce bias. Media is referenced by review-scoped URLs the FE fetches as
    blobs with the bearer token."""
    obj = subject.obj
    base = {
        "donation_type": donation_type,
        "donation_id": str(subject.donation_id),
        "review_count": subject.review_count,
        "prospective_points": subject.compute_award(),
        # Only the anon-vs-registered bit is exposed (not identity) - lets the FE
        # show a small note without re-introducing reviewer bias.
        "donor_is_anonymous": subject.owner_id is None,
    }
    if donation_type == DonationReviewType.AUDIO:
        base.update(
            {
                "audio_url": f"/api/review/audio/{obj.id}/file/",
                "audio_duration": obj.audio_duration,
                "digital_text": obj.digital_text,
                **_source_text(obj),
                **_source_file(obj, f"/api/review/audio/{obj.id}/source-file/"),
            }
        )
    elif donation_type == DonationReviewType.HANDWRITTEN:
        base.update(
            {
                "images": [
                    {
                        "id": img.id,
                        "url": f"/api/review/handwritten/{obj.id}/images/{img.id}/",
                    }
                    for img in obj.images.all().order_by("position", "id")
                ],
                "digital_text": obj.digital_text,
                **_source_text(obj),
                **_source_file(obj, f"/api/review/handwritten/{obj.id}/source-file/"),
            }
        )
    elif donation_type == DonationReviewType.RAW_TEXT:
        # One document. Anonymize: the donor's real filename can leak their
        # identity (e.g. "Ivan_CV.pdf") and bias the review - send an extension
        # only; the real name is never exposed.
        base.update(
            {
                "file_id": obj.id,
                "file": {
                    "id": obj.id,
                    "mime_type": obj.mime_type,
                    "extension": os.path.splitext(obj.original_filename or "")[1].lower(),
                    "url": f"/api/review/raw-text/{subject.donation_id}/files/{obj.id}/",
                },
                # Cutoff-gated: only true for donations created on/after the
                # PII-question deploy. The FE renders the extra question iff true;
                # the BE re-derives the same gate when validating the submit.
                "collect_pii_question": pii_question_applies(
                    donation_type, subject.unit_created_at
                ),
            }
        )
    return base


class ReviewNextView(APIView):
    """``GET /api/review/next/?type=audio|handwritten|raw_text`` - the next
    review unit this reviewer should see (scheduler: most-reviewed first). For
    raw_text the unit is a single document."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        donation_type = str(request.query_params.get("type", "")).strip()
        try:
            ip_hash = reviewer_ip_hash_from_request(request)
            subject = next_for_review(donation_type, request.user, ip_hash)
        except ReviewError as exc:
            return Response(
                {"detail": str(exc), "code": exc.code}, status=exc.status_code
            )
        if subject is None:
            return Response({"donation": None}, status=status.HTTP_200_OK)
        return Response(
            {"donation": _serialize_for_review(donation_type, subject)},
            status=status.HTTP_200_OK,
        )


class ReviewSubmitView(APIView):
    """``POST /api/review/`` - body {donation_type, donation_id, answers} plus
    {file_id} for raw_text. Records the review, finalizes per-question, credits
    35%."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ReviewSubmitThrottle]

    def post(self, request):
        data = request.data or {}
        donation_type = str(data.get("donation_type", "")).strip()
        donation_id = data.get("donation_id")
        file_id = data.get("file_id")
        # The review unit is the document for raw_text, else the submission.
        if donation_type == DonationReviewType.RAW_TEXT:
            review_unit_id = file_id
        else:
            review_unit_id = donation_id
        try:
            result = submit_review(
                donation_type=donation_type,
                review_unit_id=review_unit_id,
                user=request.user,
                reviewer_ip_hash=reviewer_ip_hash_from_request(request),
                answers=data.get("answers"),
            )
        except ReviewError as exc:
            return Response(
                {"detail": str(exc), "code": exc.code}, status=exc.status_code
            )
        audit.log(
            "donation.reviewed",
            actor=request.user,
            request=request,
            metadata={
                "donation_type": donation_type,
                "donation_id": str(donation_id),
                "file_id": file_id,
                "awarded_points": result["awarded_points"],
                "donation_status": result["donation_status"],
            },
        )
        return Response(result, status=status.HTTP_201_CREATED)


# --- review-scoped media (serve another user's media to an eligible reviewer) -

class _ReviewMediaView(APIView):
    permission_classes = [IsAuthenticated]

    def _guard(self, request, *, status_value, owner_id, owner_ip_hash):
        ip_hash = reviewer_ip_hash_from_request(request)
        if not can_review_view(
            request.user, ip_hash,
            status=status_value, owner_id=owner_id, owner_ip_hash=owner_ip_hash,
        ):
            return Response(
                {"detail": "Not available for review."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return None


class ReviewAudioFileView(_ReviewMediaView):
    def get(self, request, key):
        donation = AudioSubmission.objects.filter(pk=key).first()
        if donation is None:
            return Response(
                {"detail": "Not available for review."}, status=status.HTTP_403_FORBIDDEN
            )
        denied = self._guard(
            request, status_value=donation.status,
            owner_id=donation.owner_id, owner_ip_hash=donation.owner_ip_hash,
        )
        if denied is not None:
            return denied
        if not donation.audio_file:
            return Response(
                {"detail": "Audio file missing."}, status=status.HTTP_404_NOT_FOUND
            )
        return serve_protected_media(donation.audio_file.path)


class ReviewHandwrittenImageView(_ReviewMediaView):
    def get(self, request, key, image_id):
        donation = HandwrittenSubmission.objects.filter(pk=key).first()
        if donation is None:
            return Response(
                {"detail": "Not available for review."}, status=status.HTTP_403_FORBIDDEN
            )
        denied = self._guard(
            request, status_value=donation.status,
            owner_id=donation.owner_id, owner_ip_hash=donation.owner_ip_hash,
        )
        if denied is not None:
            return denied
        image = donation.images.filter(pk=image_id).first()
        if image is None or not image.image_file:
            return Response(
                {"detail": "Image not found."}, status=status.HTTP_404_NOT_FOUND
            )
        return serve_protected_media(image.image_file.path)


class _ReviewSourceFileView(_ReviewMediaView):
    """Serve a submission's self-uploaded source_text_file (the file a donor
    provided as the source in self-text mode) to an eligible reviewer. Inline +
    no download_name so the donor's real filename isn't leaked (anonymized
    review). Subclasses set `model`."""

    model = None

    def get(self, request, key):
        submission = self.model.objects.filter(pk=key).first()
        if submission is None:
            return Response(
                {"detail": "Not available for review."}, status=status.HTTP_403_FORBIDDEN
            )
        denied = self._guard(
            request, status_value=submission.status,
            owner_id=submission.owner_id, owner_ip_hash=submission.owner_ip_hash,
        )
        if denied is not None:
            return denied
        if not submission.source_text_file:
            return Response(
                {"detail": "Source file not found."}, status=status.HTTP_404_NOT_FOUND
            )
        return serve_protected_media(
            submission.source_text_file.path, as_attachment=False
        )


class ReviewAudioSourceFileView(_ReviewSourceFileView):
    model = AudioSubmission


class ReviewHandwrittenSourceFileView(_ReviewSourceFileView):
    model = HandwrittenSubmission


class ReviewRawTextFileView(_ReviewMediaView):
    def get(self, request, donation_id, file_id):
        donation = RawTextDonation.objects.filter(pk=donation_id).first()
        if donation is None:
            return Response(
                {"detail": "Not available for review."}, status=status.HTTP_403_FORBIDDEN
            )
        uploaded = donation.files.filter(pk=file_id).first()
        if uploaded is None or not uploaded.file:
            return Response(
                {"detail": "File not found."}, status=status.HTTP_404_NOT_FOUND
            )
        # Word docs are temporarily hidden from review (no inline renderer yet),
        # so they're not served through the review media path either.
        if raw_text_filename_is_word(uploaded.original_filename):
            return Response(
                {"detail": "Not available for review."}, status=status.HTTP_403_FORBIDDEN
            )
        # Gate on the DOCUMENT's status (a finalized file is closed even while
        # sibling documents of the same donation are still under review).
        denied = self._guard(
            request, status_value=uploaded.status,
            owner_id=donation.owner_id, owner_ip_hash=donation.owner_ip_hash,
        )
        if denied is not None:
            return denied
        # Inline view only; no download_name so the donor's real filename isn't
        # leaked to the reviewer via Content-Disposition (anonymized review).
        return serve_protected_media(uploaded.file.path, as_attachment=False)
