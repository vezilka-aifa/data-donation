"""Raw text donation flow (Донирај сопствен текст).

Drag-and-drop file submission with no OCR, no transcription. Files are
stored as-is for admin review under django-unfold. Mirrors the
ownership-token pattern used by OCR for anonymous donors.
"""

import logging
import secrets
from pathlib import Path

from django.db import transaction
from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

import audit

from .anon_donation_gate import anon_donation_block, set_anon_donation_cookie
from .choices import SubmissionStatus
from .leaderboard_points import sync_raw_text_donation_points
from .models import RawTextDonation, RawTextDonationFile
from .protected_media import serve_protected_media
from .throttles import (
    RawTextDonationAnonymousThrottle,
    RawTextDonationAuthenticatedThrottle,
    hash_client_ip,
)
from .upload_limits import (
    compute_raw_text_file_page_count,
    file_content_sha256,
    validate_raw_text_files,
)


logger = logging.getLogger(__name__)

RAW_TEXT_OWNER_TOKEN_HEADER = "X-Raw-Text-Donation-Token"
# Shown when an uploaded file is byte-for-byte identical to one already
# donated (excluding rejected donations, which a donor may re-submit).
RAW_TEXT_DUPLICATE_ERROR = "Овој документ веќе е дониран."
RAW_TEXT_ACCESS_DENIED = {
    "error": "You do not have access to this raw text donation."
}


def user_can_access_raw_text_donation(user, donation: RawTextDonation, request=None) -> bool:
    if donation.owner_id is None:
        stored = donation.owner_token or ""
        if not stored or request is None:
            return False
        supplied = request.headers.get(RAW_TEXT_OWNER_TOKEN_HEADER) or ""
        return secrets.compare_digest(supplied, stored)
    if not user or not user.is_authenticated:
        return False
    return user.id == donation.owner_id or user.is_staff


class RawTextDonationCreateView(APIView):
    """Accept a multi-file drag-and-drop donation."""

    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser]
    throttle_classes = [
        RawTextDonationAnonymousThrottle,
        RawTextDonationAuthenticatedThrottle,
    ]

    def post(self, request):
        # Anonymous daily cap (audio+handwriting+raw-text shared). No-op for
        # authenticated donors.
        blocked = anon_donation_block(request)
        if blocked is not None:
            return blocked
        files = request.FILES.getlist("files")
        if not files:
            return Response(
                {"error": "No files provided."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            validate_raw_text_files(files)
        except DRFValidationError as exc:
            return Response(exc.detail, status=status.HTTP_400_BAD_REQUEST)

        # Reject exact 1:1 replicas before any DB write. A file is a duplicate
        # if its bytes already back a non-rejected donation, or if it repeats
        # within this same batch. Computed up front so a duplicate fails the
        # whole request cleanly (no partial rows).
        file_hashes = []
        seen_hashes = set()
        for uploaded in files:
            digest = file_content_sha256(uploaded)
            already_donated = (
                RawTextDonationFile.objects.filter(content_hash=digest)
                .exclude(donation__status=SubmissionStatus.REJECTED)
                .exists()
            )
            if digest in seen_hashes or already_donated:
                return Response(
                    {"files": [RAW_TEXT_DUPLICATE_ERROR]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            seen_hashes.add(digest)
            file_hashes.append(digest)

        owner = request.user if request.user.is_authenticated else None
        owner_token = None if owner else secrets.token_hex(32)
        owner_ip_hash = None
        if owner is None:
            client_ip = self.get_client_ip(request)
            if client_ip:
                owner_ip_hash = hash_client_ip(client_ip)

        with transaction.atomic():
            donation = RawTextDonation.objects.create(
                owner=owner,
                owner_token=owner_token,
                owner_ip_hash=owner_ip_hash,
            )
            for position, uploaded in enumerate(files):
                # Pull mime / size from the uploaded handle. The mime is
                # advisory (UA-sent); the extension check in
                # validate_raw_text_files is the real gate.
                content_type = (
                    getattr(uploaded, "content_type", "") or ""
                ).split(";", 1)[0].strip().lower()
                size_bytes = int(getattr(uploaded, "size", 0) or 0)
                # Probe page count up front (rewinds the stream itself) so
                # the admin review path just sums stored values. Degrades
                # to 1 on any parse failure.
                page_count = compute_raw_text_file_page_count(uploaded)
                RawTextDonationFile.objects.create(
                    donation=donation,
                    file=uploaded,
                    original_filename=(
                        Path(getattr(uploaded, "name", "") or "").name
                    )[:255],
                    mime_type=content_type[:128],
                    size_bytes=size_bytes,
                    page_count=page_count,
                    position=position,
                    content_hash=file_hashes[position],
                )
            # Credit points immediately (PENDING); an admin reject later
            # revokes them. No-op for anonymous donors (owner=None). Runs
            # after the files exist since the score sums per-file pages.
            sync_raw_text_donation_points(donation)

        audit.log(
            "raw_text_donation.created",
            request=request,
            target=donation,
            metadata={
                "donation_id": str(donation.id),
                "file_count": len(files),
                "total_size_bytes": sum(
                    int(getattr(f, "size", 0) or 0) for f in files
                ),
                "owner_token_prefix": owner_token[:8] if owner_token else None,
            },
        )

        response = Response(
            {
                "id": str(donation.id),
                "fileCount": len(files),
                # 0 for anonymous donors; the FE end screen shows the earned
                # line only when > 0.
                "awarded_points": donation.awarded_points,
            },
            status=status.HTTP_201_CREATED,
        )
        if owner_token:
            # Mirror OCR's pattern: the token is exposed only via the
            # response header so it doesn't leak into HAR captures /
            # screenshots that focus on the JSON body.
            response[RAW_TEXT_OWNER_TOKEN_HEADER] = owner_token
        if owner is None:
            set_anon_donation_cookie(request, response)
        return response

    @staticmethod
    def get_client_ip(request) -> str:
        # NUM_PROXIES=1 means DRF will trust the last entry of
        # X-Forwarded-For; mirror that here. Falls back to REMOTE_ADDR
        # for environments without an nginx proxy.
        xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if xff:
            return xff.split(",")[-1].strip()
        return request.META.get("REMOTE_ADDR", "") or ""


class RawTextDonationFileView(APIView):
    """Owner-gated file download for a single uploaded file.

    Emits X-Accel-Redirect to nginx's /protected-media/ internal route in
    production, or streams directly in dev. Mirrors the OCR-download
    pattern; the /media/ tree is no longer publicly served.
    """

    permission_classes = [AllowAny]

    def get(self, request, donation_id, file_id):
        try:
            donation = RawTextDonation.objects.get(id=donation_id)
        except RawTextDonation.DoesNotExist:
            return Response(
                {"error": "Not found."}, status=status.HTTP_404_NOT_FOUND
            )

        if not user_can_access_raw_text_donation(
            request.user, donation, request=request
        ):
            return Response(
                RAW_TEXT_ACCESS_DENIED, status=status.HTTP_403_FORBIDDEN
            )

        try:
            uploaded = donation.files.get(id=file_id)
        except RawTextDonationFile.DoesNotExist:
            return Response(
                {"error": "Not found."}, status=status.HTTP_404_NOT_FOUND
            )

        return serve_protected_media(
            uploaded.file.path,
            content_type=uploaded.mime_type or None,
            as_attachment=True,
            download_name=uploaded.original_filename,
        )
