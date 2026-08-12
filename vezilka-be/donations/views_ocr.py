import logging
import json
import secrets
import shutil
import tempfile
import uuid
from pathlib import Path

import pymupdf as fitz
from PIL import Image
from celery import current_app
from django.conf import settings
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

import audit

from .choices import OCRSubmissionStatus
from .models import OCRSubmission
from .serializers import OCRSubmissionUpdateSerializer
from .leaderboard_points import sync_ocr_submission_points
from .tasks import prepare_ocr_submission
from .protected_media import serve_protected_media
from .throttles import (
    OCRAnonymousUploadThrottle,
    OCRAuthenticatedUploadThrottle,
    OCRConcurrentSubmissionThrottle,
    OCRStatusThrottle,
    OCRSubmitThrottle,
    OCRUpdateThrottle,
    hash_client_ip,
)
from .upload_limits import validate_ocr_total_upload_size
from .ocr_scripts.json_to_searchable_pdf import json_to_searchable_pdf as build_pdf


ACCEPTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg"}
ACCEPTED_EXTS = ACCEPTED_IMAGE_EXTS | {".pdf"}
OCR_BASE_DIR = Path(settings.MEDIA_ROOT) / "ocr_submissions"
OCR_OWNER_TOKEN_HEADER = "X-OCR-Submission-Token"
logger = logging.getLogger(__name__)
OCR_ACCESS_DENIED = {"error": "You do not have access to this OCR submission."}


def save_uploaded_file(f, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "wb") as out:
        for chunk in f.chunks():
            out.write(chunk)


def user_can_access_ocr_submission(user, submission: OCRSubmission, request=None) -> bool:
    if submission.owner_id is None:
        # Anonymous row - require the X-OCR-Submission-Token header to match
        # the token minted at upload time. Rows that predate the token field
        # (owner_token is null/empty) are locked out: OCR drafts have a
        # 10-day TTL and are easy to re-upload.
        stored = submission.owner_token or ""
        if not stored or request is None:
            return False
        supplied = request.headers.get(OCR_OWNER_TOKEN_HEADER) or ""
        return secrets.compare_digest(supplied, stored)
    if not user or not user.is_authenticated:
        return False
    return user.id == submission.owner_id or user.is_staff


def get_accessible_ocr_submission(request, job_id):
    try:
        submission = OCRSubmission.objects.get(id=job_id)
    except OCRSubmission.DoesNotExist:
        return None, Response({"error": "Not found."}, status=status.HTTP_404_NOT_FOUND)

    if not user_can_access_ocr_submission(request.user, submission, request=request):
        return None, Response(OCR_ACCESS_DENIED, status=status.HTTP_403_FORBIDDEN)

    return submission, None


def _texts_signature(ocr_json) -> list[list[str]] | None:
    """Stable signature of an OCR JSON blob's per-page word texts.

    Used by OCRSubmitView to decide whether the FE's submitted blob
    differs semantically from the worker's pristine output. Two blobs
    that produce the same signature have identical word text content
    on every page (in the same order); any other difference - key
    ordering, int↔float coercion of bbox coords, presence of optional
    metadata - is ignored as FE round-trip noise.
    """
    if not isinstance(ocr_json, dict):
        return None
    pages = ocr_json.get("pages") or []
    if not isinstance(pages, list):
        return None
    out: list[list[str]] = []
    for page in pages:
        if not isinstance(page, dict):
            out.append([])
            continue
        words = page.get("words") or []
        out.append(
            [w.get("text", "") for w in words if isinstance(w, dict)]
        )
    return out


def validate_pdf_bounds(
    pdf_path: Path, *, max_pages: int, max_dim_px: int
) -> int:
    """Open the PDF once, verify page count and per-page would-be raster
    dimensions are under their caps, and return the page count.

    Defence against PDF bombs / pathological PDFs that would OOM the Celery
    worker mid-pipeline (#24). Pixel dimensions are computed at the same
    300 DPI used by the downstream rasterisers so the rejection threshold
    matches reality.
    """
    doc = fitz.open(str(pdf_path))
    try:
        if doc.page_count > max_pages:
            raise ValueError(
                f"PDF has too many pages ({doc.page_count}; max {max_pages})."
            )
        ppi = 300.0 / 72.0
        for i, page in enumerate(doc):
            rect = page.rect
            px_w = int(rect.width * ppi)
            px_h = int(rect.height * ppi)
            if px_w > max_dim_px or px_h > max_dim_px:
                raise ValueError(
                    f"PDF page {i + 1} is too large to rasterise "
                    f"({px_w}x{px_h} px at 300 DPI; max {max_dim_px}px per side)."
                )
        return doc.page_count
    finally:
        doc.close()


def validate_image_bounds(image_path: Path, *, max_dim_px: int) -> None:
    """Reject oversized image uploads before any full decode (#103).

    ``Image.open`` reads only the header, so ``.size`` is available without
    decoding pixels. A small-file / huge-canvas image (a decompression bomb)
    is rejected here rather than OOMing the OCR worker at ``letterbox_image``
    time. ``Image.MAX_IMAGE_PIXELS`` (set in settings.py) is the process-wide
    backstop for any decode path this check doesn't gate.
    """
    try:
        with Image.open(str(image_path)) as im:
            px_w, px_h = im.size
    except Exception:
        raise ValueError("Unreadable or corrupt image file.")
    if px_w > max_dim_px or px_h > max_dim_px:
        raise ValueError(
            f"Image is too large to process ({px_w}x{px_h} px; "
            f"max {max_dim_px}px per side)."
        )


class OCRUploadView(APIView):
    parser_classes = [MultiPartParser]
    permission_classes = [AllowAny]
    throttle_classes = [
        OCRAnonymousUploadThrottle,
        OCRAuthenticatedUploadThrottle,
        # Concurrent in-flight cap stacks on top of the rate caps. The
        # rate throttles limit submissions/hour; this one limits how many
        # PROCESSING rows the actor can have at once. Without it, one
        # anon IP can open multiple long jobs in quick succession and
        # pin a chunk of the worker pool for the full duration.
        OCRConcurrentSubmissionThrottle,
    ]

    def post(self, request):
        files = request.FILES.getlist("files")
        if not files:
            return Response(
                {"error": "No files provided."}, status=status.HTTP_400_BAD_REQUEST
            )
        try:
            validate_ocr_total_upload_size(files)
        except DRFValidationError as exc:
            return Response(exc.detail, status=status.HTTP_400_BAD_REQUEST)

        # The user-facing Cyrillic/Latin radio was removed; Tesseract now
        # always runs in combined mkd+eng mode (see
        # `_resolve_tesseract_language`). Older FE clients still in the
        # wild may POST `language=script/Latin` etc. - accept and discard
        # so we don't 400 them while the deploy rolls out.
        language = "mkd+eng"

        for f in files:
            ext = Path(f.name).suffix.lower()
            if ext not in ACCEPTED_EXTS:
                return Response(
                    {"error": f"Unsupported file type: {f.name}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        owner = request.user if request.user.is_authenticated else None
        # Per-actor page cap. Anon traffic is more abuse-prone and has
        # no notification-email recovery path, so it's capped lower.
        max_pages = (
            settings.OCR_MAX_PDF_PAGES_AUTH
            if owner is not None
            else settings.OCR_MAX_PDF_PAGES_ANON
        )

        job_id = str(uuid.uuid4())
        upload_dir = OCR_BASE_DIR / job_id / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)

        # Don't use the user-supplied filename on disk. Django's MultiPartParser
        # strips directory separators, but a basename like `.htaccess` /
        # `index.html` / `web.config` could still be planted under
        # /app/media/ocr_submissions/<job>/uploads/ (served by nginx).
        # Store with a UUID + the validated extension.
        saved_paths: list[Path] = []
        for f in files:
            ext = Path(f.name).suffix.lower()
            safe_name = f"{uuid.uuid4().hex}{ext}"
            dest = upload_dir / safe_name
            save_uploaded_file(f, dest)
            saved_paths.append(dest)

        single_pdf_upload = (
            len(saved_paths) == 1 and saved_paths[0].suffix.lower() == ".pdf"
        )

        if single_pdf_upload:
            try:
                expected_page_count = validate_pdf_bounds(
                    saved_paths[0],
                    max_pages=max_pages,
                    max_dim_px=settings.OCR_MAX_PAGE_PIXELS_PER_DIM,
                )
            except ValueError as exc:
                return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        else:
            if len(saved_paths) > max_pages:
                return Response(
                    {
                        "error": (
                            f"Upload has too many pages "
                            f"({len(saved_paths)}; max {max_pages})."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # Bound each image's canvas BEFORE the worker decodes it
            # (#103). PDFs in a multi-file upload are still page/dim-checked
            # downstream by the rasteriser; here we gate the image bomb.
            for p in saved_paths:
                if p.suffix.lower() in ACCEPTED_IMAGE_EXTS:
                    try:
                        validate_image_bounds(
                            p, max_dim_px=settings.OCR_MAX_PAGE_PIXELS_PER_DIM
                        )
                    except ValueError as exc:
                        return Response(
                            {"error": str(exc)},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
            expected_page_count = len(saved_paths)

        # Auto-fill the completion-notification recipient from the
        # authenticated user's account email - no client-side opt-in field.
        # Anonymous uploads and accounts without an email leave this None,
        # which makes _queue_ocr_completion_email_once skip silently.
        notification_email = owner.email if owner and owner.email else None
        # Mint an ownership token for anonymous uploads (sole proof of
        # ownership for cancel/status/update/submit/preview calls).
        owner_token = None if owner is not None else secrets.token_hex(32)
        # IP hash for the per-IP concurrency throttle (stored on every
        # submission, anon or auth, so a future scheduler tweak can use
        # it for ranking without a migration).
        client_ip = (
            request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip()
            or request.META.get("REMOTE_ADDR")
            or ""
        )
        owner_ip_hash = hash_client_ip(client_ip) if client_ip else None

        document_name = (files[0].name if files else "")[:255]

        submission = OCRSubmission.objects.create(
            owner=owner,
            owner_token=owner_token,
            owner_ip_hash=owner_ip_hash,
            status=OCRSubmissionStatus.PROCESSING,
            notification_email=notification_email,
            page_count=expected_page_count,
            document_name=document_name,
        )

        # Single enqueue path - prepare_ocr_submission opens the PDF /
        # copies images, sets the real page_count, then enqueues the
        # first batch at priority=9. The view never touches Tesseract or
        # PIL; gunicorn returns 201 in a few hundred ms.
        task = prepare_ocr_submission.apply_async(
            args=[
                str(submission.id),
                [str(p) for p in saved_paths],
                language,
            ],
            priority=int(settings.OCR_FIRST_BATCH_PRIORITY),
        )
        submission.celery_task_id = task.id
        submission.save(update_fields=["celery_task_id"])

        audit.log(
            "ocr.started",
            request=request,
            target=submission,
            metadata={
                "submission_id": str(submission.id),
                "page_count": submission.page_count,
                "language": language,
                "file_count": len(files),
                "total_size_bytes": sum(f.size for f in files if hasattr(f, "size")),
                "pipeline": "per_batch_scheduler",
                "owner_token_prefix": owner_token[:8] if owner_token else None,
            },
        )

        response = Response(
            {
                "jobId": str(submission.id),
                "previewPdfUrl": f"/api/ocr/preview/{submission.id}/",
            },
            status=status.HTTP_201_CREATED,
        )
        if owner_token:
            response[OCR_OWNER_TOKEN_HEADER] = owner_token
        return response


class OCRPreviewView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, job_id):
        submission, error_response = get_accessible_ocr_submission(request, job_id)
        if error_response is not None:
            return error_response

        pdf_path = Path(settings.MEDIA_ROOT) / submission.preview_pdf.name
        if not pdf_path.exists():
            return Response(
                {"error": "Preview PDF not found."}, status=status.HTTP_404_NOT_FOUND
            )

        return serve_protected_media(pdf_path, content_type="application/pdf")


class OCRCancelView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, job_id):
        submission, error_response = get_accessible_ocr_submission(request, job_id)
        if error_response is not None:
            return error_response

        if submission.status == OCRSubmissionStatus.CANCELLED:
            return Response({"status": "cancelled"}, status=status.HTTP_200_OK)

        if submission.status != OCRSubmissionStatus.PROCESSING:
            return Response(
                {
                    "error": "OCR job is not in processing state.",
                    "status": submission.status,
                },
                status=status.HTTP_409_CONFLICT,
            )

        submission.status = OCRSubmissionStatus.CANCELLED
        submission.save(update_fields=["status", "updated_at"])

        audit.log(
            "ocr.cancelled",
            request=request,
            target=submission,
            metadata={
                "submission_id": str(submission.id),
                "celery_task_id": submission.celery_task_id,
            },
        )

        if submission.celery_task_id:
            try:
                current_app.control.revoke(
                    submission.celery_task_id,
                    terminate=True,
                )
            except Exception:
                logger.exception(
                    "Failed to revoke OCR task %s for submission %s",
                    submission.celery_task_id,
                    submission.id,
                )

        return Response({"status": "cancelled"}, status=status.HTTP_200_OK)


class OCRStatusView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [OCRStatusThrottle]

    @staticmethod
    def _draft_expired_response(submission: OCRSubmission):
        expires_at = submission.draft_edit_expires_at
        if (
            submission.status in OCRSubmission.DRAFT_EDITABLE_STATUSES
            and expires_at
            and timezone.now() > expires_at
        ):
            return Response(
                {
                    "error": "OCR draft has expired.",
                    "expires_at": expires_at.isoformat(),
                },
                status=status.HTTP_410_GONE,
            )
        return None

    @staticmethod
    def _progress_payload(submission: OCRSubmission) -> dict:
        # #109 - `previewAvailable` lets a smart FE wait for the
        # `prepare_ocr_uploads` task to write the preview PDF before
        # fetching /api/ocr/preview/<id>/; the previous synchronous
        # rasterisation has been moved to Celery so the preview file
        # is briefly absent (~1-5 s) after upload returns 201. The
        # FE's existing status polling already refreshes the preview
        # URL with a cacheBuster on every batch tick, so even without
        # checking `previewAvailable` it will retry react-pdf
        # rendering - this field just lets it skip the loading-error
        # flash on the first poll cycle.
        return {
            "pageCount": submission.page_count,
            "processedPageCount": submission.processed_page_count,
            "totalBatchCount": submission.total_batch_count,
            "completedBatchCount": submission.completed_batch_count,
            "previewAvailable": bool(
                submission.preview_pdf and submission.preview_pdf.name
            ),
            "documentName": submission.document_name,
        }

    @staticmethod
    def _resolve_partial_json(
        submission: OCRSubmission,
        *,
        since: int = 0,
    ) -> tuple[dict | None, int]:
        """Per-page merge of initial (worker output) + latest (user edits),
        optionally filtered to "pages > since" for delta polling.

        Two stores, two writers:
          - `initial_ocr_json` - worker writes a fresh snapshot at every
            batch boundary; pages 1..N as Tesseract produced them.
          - `latest_ocr_json` - user PATCH'd via OCRUpdateView; pages
            the user has seen + possibly edited, at the moment they
            saved.

        The user can start editing while OCR is still running. Without
        merging on read, polling would either (a) overwrite the user's
        in-progress edits with fresh worker output, or (b) hide newly
        OCR'd pages the user hasn't yet seen behind the user's last
        save. We do per-page merging: user's page wins where present,
        worker's page fills any gap.

        Delta filter: `since` is the highest page number the caller
        already has. We return only `page > since`. This bounds
        response size + worker memory by OCR_BATCH_SIZE regardless of
        submission size - previously every poll returned the full
        cumulative blob and SIGKILL'd gunicorn workers on 300+ page
        jobs. The pre-filter count is returned alongside so
        `_partial_payload` can keep reporting accurate
        `availablePageCount` without the caller scanning the
        post-filter list.

        Returns (partial_payload | None, available_page_count). Returns
        (None, count) when the merge has 0 pages OR when filtering
        leaves nothing to send - the FE can detect "nothing new" from
        `availablePageCount` advancing past its local length without
        the response carrying any pages.
        """
        initial = (
            submission.initial_ocr_json
            if isinstance(submission.initial_ocr_json, dict)
            else None
        )
        latest = (
            submission.latest_ocr_json
            if isinstance(submission.latest_ocr_json, dict)
            else None
        )

        if latest is None and initial is None:
            return None, 0

        if latest is None:
            merged_pages = list(initial.get("pages") or [])
            page_count_hint = initial.get("pageCount")
        elif initial is None:
            merged_pages = list(latest.get("pages") or [])
            page_count_hint = latest.get("pageCount")
        else:
            latest_pages = latest.get("pages") or []
            initial_pages = initial.get("pages") or []
            latest_nums = {
                p.get("page") for p in latest_pages if isinstance(p, dict)
            }
            merged_pages = list(latest_pages)
            for ip in initial_pages:
                if isinstance(ip, dict) and ip.get("page") not in latest_nums:
                    merged_pages.append(ip)
            merged_pages.sort(
                key=lambda p: p.get("page", 0) if isinstance(p, dict) else 0
            )
            page_count_hint = initial.get("pageCount") or latest.get("pageCount")

        available_count = len(merged_pages)

        if since > 0:
            filtered_pages = [
                p
                for p in merged_pages
                if isinstance(p, dict) and p.get("page", 0) > since
            ]
        else:
            filtered_pages = merged_pages

        if not filtered_pages:
            return None, available_count

        return (
            {
                "pageCount": page_count_hint or available_count,
                "pages": filtered_pages,
            },
            available_count,
        )

    @staticmethod
    def _partial_payload(available_count: int) -> dict:
        return {
            "availablePageCount": available_count,
            "partialJsonAvailable": available_count > 0,
        }

    @staticmethod
    def _edit_payload(submission: OCRSubmission) -> dict:
        expires_at = submission.draft_edit_expires_at
        return {
            "editExpiresAt": expires_at.isoformat() if expires_at else None,
            "isEditAvailable": submission.is_draft_edit_available,
        }

    def get(self, request, job_id):
        submission, error_response = get_accessible_ocr_submission(request, job_id)
        if error_response is not None:
            return error_response

        draft_expired = self._draft_expired_response(submission)
        if draft_expired is not None:
            return draft_expired

        include_partial_json = str(
            request.query_params.get("includePartialJson", "")
        ).strip().lower() in {"1", "true", "yes"}

        # Delta polling: FE sends `since=N` (= count of pages it already
        # holds locally) and we return only pages with `page > N`. Bounds
        # response size + worker memory per poll regardless of submission
        # size. since=0 (or absent) keeps the legacy "full cumulative
        # payload" behaviour for backward-compatible callers.
        try:
            since = max(0, int(request.query_params.get("since", "0")))
        except (TypeError, ValueError):
            since = 0

        latest_json, available_count = self._resolve_partial_json(
            submission, since=since
        )

        processing_payload = {
            "status": "processing",
            **self._progress_payload(submission),
            **self._partial_payload(available_count),
        }
        failed_payload = {
            "status": "failed",
            **self._progress_payload(submission),
            **self._partial_payload(available_count),
        }
        cancelled_payload = {
            "status": "cancelled",
            **self._progress_payload(submission),
            **self._partial_payload(available_count),
        }
        if submission.status in OCRSubmission.DRAFT_EDITABLE_STATUSES:
            edit_payload = self._edit_payload(submission)
            processing_payload.update(edit_payload)
            failed_payload.update(edit_payload)

        # The "done" payload used to ship `submission.effective_json` in
        # a top-level `json` field - that bypassed the delta filter and
        # produced 8+ MB responses the moment status flipped to READY,
        # OOM-killing gunicorn workers right as the user pressed заврши
        # (the in-flight submit FileResponse died mid-stream → "Submit
        # failed" toast even though the row had already saved as
        # COMPLETED). Done now reuses the `partialJson` channel like
        # the other terminal-state payloads - `since` controls payload
        # size identically: cumulative-state FE (since=N=total) gets
        # `partialJson=None`; fresh-refresh FE (since=0) gets the full
        # snapshot inside `partialJson`. No more unbounded `json` field.
        done_payload = {
            "status": "done",
            **self._progress_payload(submission),
            **self._partial_payload(available_count),
        }
        if submission.status in OCRSubmission.DRAFT_EDITABLE_STATUSES:
            done_payload.update(self._edit_payload(submission))

        if include_partial_json and isinstance(latest_json, dict):
            processing_payload["partialJson"] = latest_json
            failed_payload["partialJson"] = latest_json
            cancelled_payload["partialJson"] = latest_json
            done_payload["partialJson"] = latest_json

        if submission.status == OCRSubmissionStatus.PROCESSING:
            return Response(processing_payload)

        if submission.status == OCRSubmissionStatus.FAILED:
            return Response(failed_payload)

        if submission.status == OCRSubmissionStatus.CANCELLED:
            return Response(cancelled_payload)
        return Response(done_payload)


class OCRUpdateView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [OCRUpdateThrottle]

    def patch(self, request, job_id):
        submission, error_response = get_accessible_ocr_submission(request, job_id)
        if error_response is not None:
            return error_response

        if submission.status == OCRSubmissionStatus.CANCELLED:
            return Response(
                {"error": "OCR job has been cancelled."},
                status=status.HTTP_409_CONFLICT,
            )

        expires_at = submission.draft_edit_expires_at
        if (
            submission.status in OCRSubmission.DRAFT_EDITABLE_STATUSES
            and expires_at
            and timezone.now() > expires_at
        ):
            return Response(
                {
                    "error": "OCR draft has expired.",
                    "expires_at": expires_at.isoformat(),
                },
                status=status.HTTP_410_GONE,
            )

        serializer = OCRSubmissionUpdateSerializer(
            submission, data=request.data, partial=True
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        previous_owner_id = submission.owner_id
        serializer.save(status=OCRSubmissionStatus.EDITED)
        sync_ocr_submission_points(submission, previous_owner_id=previous_owner_id)
        return Response({"status": "updated"})


class OCRSubmitView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [OCRSubmitThrottle]

    def post(self, request, job_id):
        submission, error_response = get_accessible_ocr_submission(request, job_id)
        if error_response is not None:
            return error_response

        if submission.status == OCRSubmissionStatus.CANCELLED:
            return Response(
                {"error": "OCR job has been cancelled."},
                status=status.HTTP_409_CONFLICT,
            )

        expires_at = submission.draft_edit_expires_at
        if (
            submission.status in OCRSubmission.DRAFT_EDITABLE_STATUSES
            and expires_at
            and timezone.now() > expires_at
        ):
            return Response(
                {
                    "error": "OCR draft has expired.",
                    "expires_at": expires_at.isoformat(),
                },
                status=status.HTTP_410_GONE,
            )

        serializer = OCRSubmissionUpdateSerializer(
            submission, data=request.data, partial=True
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        previous_owner_id = submission.owner_id
        completed_at = submission.completed_at or timezone.now()
        # Capture the pristine worker output BEFORE the FE's latest_ocr_json
        # is written by serializer.save(), so we can detect whether the
        # user actually changed anything semantic.
        previous_initial = submission.initial_ocr_json
        serializer.save(status=OCRSubmissionStatus.COMPLETED, completed_at=completed_at)
        submission.refresh_from_db()

        out_dir = OCR_BASE_DIR / str(submission.id)
        final_pdf_path = out_dir / "final_searchable.pdf"

        # Detect "did the user edit anything?" by comparing word TEXTS
        # only, page-by-page. A deep-equality compare of the JSON blobs
        # is unreliable: the FE round-trip (JS → JSON → DRF) re-orders
        # dict keys and may coerce int↔float on numeric fields like
        # bbox coords, so initial != latest fires on every Finish even
        # when the user didn't change a single word. Texts are the only
        # thing the editor actually mutates, so they're the reliable
        # signal. Skipping the rebuild here is what makes Finish-on-
        # an-unedited-job sub-second instead of ~10 s.
        edits_applied = _texts_signature(previous_initial) != _texts_signature(
            submission.latest_ocr_json
        )
        needs_rebuild = edits_applied or not final_pdf_path.exists()

        if needs_rebuild:
            final_json = submission.effective_json or {"pageCount": 0, "pages": []}
            pages = final_json.get("pages", [])
            image_paths = submission.preprocessed_images or []
            out_dir.mkdir(parents=True, exist_ok=True)

            with tempfile.TemporaryDirectory(prefix="ocr_submit_") as tmpdir:
                tmpdir_path = Path(tmpdir)
                page_pdfs: list[Path] = []
                for i, (page_json, image_path) in enumerate(zip(pages, image_paths)):
                    page_pdf = tmpdir_path / f"page_{i + 1}.pdf"
                    json_tmp = tmpdir_path / f"page_{i + 1}.json"
                    with open(json_tmp, "w", encoding="utf-8") as f:
                        json.dump(page_json, f, ensure_ascii=False)
                    build_pdf(str(json_tmp), image_path, str(page_pdf))
                    page_pdfs.append(page_pdf)

                if len(page_pdfs) == 1:
                    shutil.copyfile(str(page_pdfs[0]), str(final_pdf_path))
                elif page_pdfs:
                    merged = fitz.open()
                    try:
                        for p in page_pdfs:
                            with fitz.open(str(p)) as part:
                                merged.insert_pdf(part)
                        merged.save(str(final_pdf_path))
                    finally:
                        merged.close()

        sync_ocr_submission_points(submission, previous_owner_id=previous_owner_id)

        response = serve_protected_media(
            final_pdf_path,
            content_type="application/pdf",
            as_attachment=True,
            download_name="searchable.pdf",
        )
        # Surface the points credited for this job so the OCR end screen can
        # show "you earned X points". A header because the body is the PDF
        # blob; it rides through nginx X-Accel the same way Content-Disposition
        # above does. 0 for anonymous donors.
        response["X-Awarded-Points"] = str(submission.awarded_points or 0)
        return response


class OCRDownloadView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, job_id):
        submission, error_response = get_accessible_ocr_submission(request, job_id)
        if error_response is not None:
            return error_response

        if submission.status != OCRSubmissionStatus.COMPLETED:
            return Response(
                {"error": "OCR artifact is not ready for download yet."},
                status=status.HTTP_409_CONFLICT,
            )

        expires_at = submission.download_expires_at
        if expires_at and timezone.now() > expires_at:
            return Response(
                {
                    "error": "OCR download has expired.",
                    "expires_at": expires_at.isoformat(),
                },
                status=status.HTTP_410_GONE,
            )

        downloadable_pdf_path = submission.downloadable_pdf_path
        if downloadable_pdf_path is None:
            return Response(
                {"error": "OCR downloadable artifact not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return serve_protected_media(
            downloadable_pdf_path,
            content_type="application/pdf",
            as_attachment=True,
            download_name=f"searchable-{submission.id}.pdf",
        )
