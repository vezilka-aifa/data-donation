"""Owner-initiated deletion of a profile submission, any type.

A single endpoint - DELETE /api/users/me/submissions/<kind>/<pk>/ - lets an
authenticated user remove their own audio / handwritten / OCR / raw-text /
scanned-check entry. It runs the type's file/side-effect cleanup, deletes the
row, and recalculates the owner's leaderboard points (so an accepted
submission's points are revoked). The profile feed is auth-only, so only the
owner's rows are ever shown - hence a plain owner check (no anon token).
"""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from django.db import transaction

import audit

from .cleanup import (
    cleanup_audio_submission,
    cleanup_handwritten_submission,
    cleanup_ocr_submission,
    cleanup_raw_text_donation,
    cleanup_scanned_text_check,
)
from .leaderboard_points import recalculate_user_points
from .models import (
    AudioSubmission,
    HandwrittenSubmission,
    OCRSubmission,
    RawTextDonation,
    ScannedTextCheck,
)


class MySubmissionDeleteView(APIView):
    permission_classes = [IsAuthenticated]

    # kind → (model, cleanup fn, audit target type)
    _KINDS = {
        "audio": (AudioSubmission, cleanup_audio_submission, "donations.audiosubmission"),
        "handwritten": (
            HandwrittenSubmission,
            cleanup_handwritten_submission,
            "donations.handwrittensubmission",
        ),
        "ocr": (OCRSubmission, cleanup_ocr_submission, "donations.ocrsubmission"),
        "raw_text": (RawTextDonation, cleanup_raw_text_donation, "donations.rawtextdonation"),
        "scanned_checks": (
            ScannedTextCheck,
            cleanup_scanned_text_check,
            "donations.scannedtextcheck",
        ),
    }

    def delete(self, request, kind, pk):
        spec = self._KINDS.get(kind)
        if spec is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        model, cleanup, audit_type = spec

        obj = model.objects.filter(pk=pk).first()
        # Single 404 for "missing" and "not yours" - don't leak existence.
        if obj is None or obj.owner_id != request.user.id:
            return Response(status=status.HTTP_404_NOT_FOUND)

        deleted_pk = str(obj.pk)
        metadata = {
            "kind": kind,
            "status": getattr(obj, "status", None),
            "awarded_points": getattr(obj, "awarded_points", None),
            "via": "owner_delete",
        }

        with transaction.atomic():
            cleanup(obj)
            obj.delete()
            recalculate_user_points(request.user.id)

        audit.log(
            "donation.deleted",
            request=request,
            target={
                "type": audit_type,
                "id": deleted_pk,
                "repr": f"{model.__name__}({deleted_pk})",
            },
            metadata=metadata,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
