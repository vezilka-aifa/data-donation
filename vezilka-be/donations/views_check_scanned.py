"""Scanned-text review pool (Провери скениран текст).

Admin uploads PDFs → backend pre-OCRs → users claim N pages, edit the
pre-OCR'd text, submit, earn 1 point per page.

The pool resource (ScannedTextDocument) is shared and long-lived; each
user gets an atomic, TTL'd claim (ScannedTextCheck) over a slice of
its pages. Submit flips the claim, awards points, and moves the pages
from `claimed_page_indices` to `verified_page_indices`. Cancel + the
beat janitor release the pages back into the pool.
"""

import logging
import secrets
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

import audit

from .choices import ScannedTextCheckStatus, ScannedTextDocumentStatus
from .leaderboard_points import sync_scanned_text_check_points
from .models import ScannedTextCheck, ScannedTextDocument
from .protected_media import serve_protected_media
from .throttles import (
    ScannedTextClaimAnonymousThrottle,
    ScannedTextClaimAuthenticatedThrottle,
    ScannedTextSubmitThrottle,
    ScannedTextUpdateThrottle,
    hash_client_ip,
)


logger = logging.getLogger(__name__)

SCANNED_TEXT_CLAIM_TOKEN_HEADER = "X-Scanned-Text-Claim-Token"
SCANNED_TEXT_ACCESS_DENIED = {
    "error": "You do not have access to this scanned text claim."
}


def _get_client_ip(request) -> str:
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        return xff.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "") or ""


def user_can_access_claim(user, claim: ScannedTextCheck, request=None) -> bool:
    if claim.owner_id is None:
        stored = claim.owner_token or ""
        if not stored or request is None:
            return False
        supplied = request.headers.get(SCANNED_TEXT_CLAIM_TOKEN_HEADER) or ""
        return secrets.compare_digest(supplied, stored)
    if not user or not user.is_authenticated:
        return False
    return user.id == claim.owner_id or user.is_staff


def _claim_to_payload(claim: ScannedTextCheck, *, include_pages: bool) -> dict:
    document = claim.document
    pages_payload: list[dict] = []
    page_indices = list(claim.claimed_page_indices or [])
    if include_pages:
        # Pull just the claimed pages out of the document's full
        # initial_ocr_json. The FE shows them in the order they were
        # claimed (which is the order they appear in the document).
        document_pages = (
            (document.initial_ocr_json or {}).get("pages") or []
        )
        user_pages_by_index = {}
        if isinstance(claim.latest_ocr_json, dict):
            for page in claim.latest_ocr_json.get("pages") or []:
                if isinstance(page, dict) and "page" in page:
                    user_pages_by_index[int(page["page"]) - 1] = page

        for idx in page_indices:
            base = next(
                (p for p in document_pages if isinstance(p, dict)
                 and int(p.get("page", -1)) - 1 == idx),
                None,
            )
            payload = user_pages_by_index.get(idx) or base or {"page": idx + 1, "words": []}
            page_image_url = reverse(
                "scanned-text-page-image",
                kwargs={"claim_id": claim.id, "page_index": idx},
            )
            pages_payload.append(
                {
                    "pageIndex": idx,
                    "pageNumber": idx + 1,
                    "imageUrl": page_image_url,
                    "ocrJson": payload,
                }
            )
    return {
        "claimId": str(claim.id),
        "documentId": str(document.id),
        "documentTitle": document.title,
        "status": claim.status,
        "pageCount": len(page_indices),
        "pageIndices": page_indices,
        "awardedPoints": claim.awarded_points,
        "claimedAt": claim.claimed_at.isoformat(),
        "expiresAt": claim.expires_at.isoformat() if claim.expires_at else None,
        "submittedAt": claim.submitted_at.isoformat() if claim.submitted_at else None,
        "pages": pages_payload,
    }


def _allocate_pages(document: ScannedTextDocument, page_count: int) -> list[int]:
    """Pick up to `page_count` consecutive un-claimed, un-verified
    indices from the document. Returns them in ascending order. Caller
    must hold a row-level lock on the document.
    """
    unavailable = set(document.claimed_page_indices or []) | set(
        document.verified_page_indices or []
    )
    available = [
        idx for idx in range(document.page_count) if idx not in unavailable
    ]
    return available[:page_count]


class ScannedTextClaimView(APIView):
    """POST /api/check-scanned/claim/ - atomically reserve N pages."""

    permission_classes = [AllowAny]
    throttle_classes = [
        ScannedTextClaimAnonymousThrottle,
        ScannedTextClaimAuthenticatedThrottle,
    ]

    def post(self, request):
        # Every claim is a fixed-size batch. The client's pageCount (if it
        # sends one) is ignored - the server is authoritative so a crafted
        # request can't reserve a larger slice of the pool. The last page
        # of a document may yield fewer than the full batch; that's fine.
        requested_pages = int(settings.SCANNED_TEXT_PAGES_PER_CLAIM)

        owner = request.user if request.user.is_authenticated else None
        owner_token = None if owner else secrets.token_hex(32)
        owner_ip_hash = None
        if owner is None:
            client_ip = _get_client_ip(request)
            if client_ip:
                owner_ip_hash = hash_client_ip(client_ip)

        ttl_hours = int(settings.SCANNED_TEXT_CLAIM_TTL_HOURS)

        with transaction.atomic():
            # Walk the READY documents oldest-first so the pool drains
            # in upload order; lock each row before reading its arrays
            # so two parallel claimers can't allocate the same page.
            candidate_qs = (
                ScannedTextDocument.objects.select_for_update()
                .filter(status=ScannedTextDocumentStatus.READY)
                .order_by("created_at", "id")
            )
            allocated_doc: ScannedTextDocument | None = None
            allocated_pages: list[int] = []
            for document in candidate_qs:
                pages = _allocate_pages(document, requested_pages)
                if pages:
                    allocated_doc = document
                    allocated_pages = pages
                    break

            if not allocated_doc:
                return Response(
                    {
                        "error": (
                            "Засега нема нови документи за проверка. "
                            "Обиди се повторно подоцна."
                        ),
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            allocated_doc.claimed_page_indices = list(
                allocated_doc.claimed_page_indices or []
            ) + allocated_pages
            allocated_doc.save(
                update_fields=["claimed_page_indices", "updated_at"]
            )

            claim = ScannedTextCheck.objects.create(
                document=allocated_doc,
                owner=owner,
                owner_token=owner_token,
                owner_ip_hash=owner_ip_hash,
                claimed_page_indices=allocated_pages,
                expires_at=timezone.now() + timedelta(hours=ttl_hours),
            )

        audit.log(
            "scanned_text_check.claimed",
            request=request,
            target=claim,
            metadata={
                "claim_id": str(claim.id),
                "document_id": str(allocated_doc.id),
                "page_count": len(allocated_pages),
                "owner_token_prefix": owner_token[:8] if owner_token else None,
            },
        )

        response = Response(
            _claim_to_payload(claim, include_pages=True),
            status=status.HTTP_201_CREATED,
        )
        if owner_token:
            response[SCANNED_TEXT_CLAIM_TOKEN_HEADER] = owner_token
        return response


def _get_accessible_claim(request, claim_id):
    try:
        claim = ScannedTextCheck.objects.select_related("document").get(
            id=claim_id
        )
    except ScannedTextCheck.DoesNotExist:
        return None, Response(
            {"error": "Not found."}, status=status.HTTP_404_NOT_FOUND
        )
    if not user_can_access_claim(request.user, claim, request=request):
        return None, Response(
            SCANNED_TEXT_ACCESS_DENIED, status=status.HTTP_403_FORBIDDEN
        )
    return claim, None


class ScannedTextCheckStatusView(APIView):
    """GET /api/check-scanned/<claim_id>/status/"""

    permission_classes = [AllowAny]

    def get(self, request, claim_id):
        claim, err = _get_accessible_claim(request, claim_id)
        if err:
            return err
        return Response(_claim_to_payload(claim, include_pages=True))


class ScannedTextCheckUpdateView(APIView):
    """PATCH /api/check-scanned/<claim_id>/ - partial save during edit."""

    permission_classes = [AllowAny]
    throttle_classes = [ScannedTextUpdateThrottle]

    def patch(self, request, claim_id):
        claim, err = _get_accessible_claim(request, claim_id)
        if err:
            return err
        if claim.status != ScannedTextCheckStatus.ACTIVE:
            return Response(
                {"error": f"Claim is {claim.status}; edits are locked."},
                status=status.HTTP_409_CONFLICT,
            )

        latest = request.data.get("latestOcrJson") or request.data.get(
            "latest_ocr_json"
        )
        if not isinstance(latest, dict):
            return Response(
                {"error": "latestOcrJson must be an object."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        ScannedTextCheck.objects.filter(pk=claim.pk).update(
            latest_ocr_json=latest,
            updated_at=timezone.now(),
        )
        return Response({"status": "updated"})


class ScannedTextCheckSubmitView(APIView):
    """POST /api/check-scanned/<claim_id>/submit/ - finalize + award."""

    permission_classes = [AllowAny]
    throttle_classes = [ScannedTextSubmitThrottle]

    def post(self, request, claim_id):
        claim, err = _get_accessible_claim(request, claim_id)
        if err:
            return err
        if claim.status != ScannedTextCheckStatus.ACTIVE:
            return Response(
                {"error": f"Claim is {claim.status}; cannot submit."},
                status=status.HTTP_409_CONFLICT,
            )

        # Optional last-second edit blob included with the submit.
        latest = request.data.get("latestOcrJson") or request.data.get(
            "latest_ocr_json"
        )

        with transaction.atomic():
            document = ScannedTextDocument.objects.select_for_update().get(
                pk=claim.document_id
            )
            released = set(claim.claimed_page_indices or [])
            document.claimed_page_indices = [
                idx for idx in document.claimed_page_indices
                if idx not in released
            ]
            document.verified_page_indices = sorted(
                set(document.verified_page_indices or []) | released
            )
            document.save(
                update_fields=[
                    "claimed_page_indices",
                    "verified_page_indices",
                    "updated_at",
                ]
            )

            now = timezone.now()
            update_fields = {
                "status": ScannedTextCheckStatus.SUBMITTED,
                "submitted_at": now,
                "updated_at": now,
            }
            if isinstance(latest, dict):
                update_fields["latest_ocr_json"] = latest
            ScannedTextCheck.objects.filter(pk=claim.pk).update(**update_fields)
            claim.refresh_from_db()

        sync_scanned_text_check_points(claim)

        audit.log(
            "scanned_text_check.submitted",
            request=request,
            target=claim,
            metadata={
                "claim_id": str(claim.id),
                "document_id": str(claim.document_id),
                "page_count": len(claim.claimed_page_indices or []),
                "awarded_points": claim.awarded_points,
            },
        )

        return Response(_claim_to_payload(claim, include_pages=False))


class ScannedTextCheckCancelView(APIView):
    """POST /api/check-scanned/<claim_id>/cancel/ - release pages."""

    permission_classes = [AllowAny]

    def post(self, request, claim_id):
        claim, err = _get_accessible_claim(request, claim_id)
        if err:
            return err
        if claim.status != ScannedTextCheckStatus.ACTIVE:
            # Idempotent: already-terminal claim returns 200.
            return Response({"status": claim.status})

        with transaction.atomic():
            document = ScannedTextDocument.objects.select_for_update().get(
                pk=claim.document_id
            )
            released = set(claim.claimed_page_indices or [])
            document.claimed_page_indices = [
                idx for idx in document.claimed_page_indices
                if idx not in released
            ]
            document.save(
                update_fields=["claimed_page_indices", "updated_at"]
            )

            ScannedTextCheck.objects.filter(pk=claim.pk).update(
                status=ScannedTextCheckStatus.CANCELLED,
                updated_at=timezone.now(),
            )

        audit.log(
            "scanned_text_check.cancelled",
            request=request,
            target=claim,
            metadata={
                "claim_id": str(claim.id),
                "released_pages": list(released),
            },
        )

        return Response({"status": "cancelled"})


class ScannedTextPageImageView(APIView):
    """Stream a single pre-rasterized page image to the claim owner."""

    permission_classes = [AllowAny]

    def get(self, request, claim_id, page_index):
        claim, err = _get_accessible_claim(request, claim_id)
        if err:
            return err
        try:
            idx = int(page_index)
        except (TypeError, ValueError):
            return Response(
                {"error": "Invalid page index."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if idx not in (claim.claimed_page_indices or []):
            # Don't leak whether the index exists in the document - the
            # only legitimate request is for a page the claim owns.
            return Response(
                {"error": "Page not in this claim."},
                status=status.HTTP_403_FORBIDDEN,
            )

        rel_paths = claim.document.preprocessed_images or []
        if idx >= len(rel_paths):
            return Response(
                {"error": "Page image missing."},
                status=status.HTTP_404_NOT_FOUND,
            )

        abs_path = Path(settings.MEDIA_ROOT) / rel_paths[idx]
        return serve_protected_media(abs_path, content_type="image/png")
