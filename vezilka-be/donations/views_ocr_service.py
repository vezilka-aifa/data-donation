"""Public OCR-service API.

A thin, authenticated proxy in front of the private dots.ocr engine that runs on
the GPU box (reached over Tailscale). Professors / the platform submit a document
with a shared header and poll for a searchable PDF. Each job is tracked in
`OcrServiceJob` for auditing/quotas; the engine owns the artifacts + progress.

Distinct from the donation-platform OCR flow (`views_ocr.py`, `OCRSubmission`,
with its HITL editor) — this is fire-and-forget document -> searchable PDF.
"""
import hashlib
import logging
import secrets
import tempfile
from pathlib import Path

import requests
from django.conf import settings
from django.http import StreamingHttpResponse
from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

import audit

from .choices import OcrServiceJobStatus
from .models import OcrServiceJob
from .throttles import (
    OcrServiceStatusThrottle,
    OcrServiceUploadThrottle,
)
from .upload_limits import validate_total_upload_size
from .views_ocr import (
    ACCEPTED_EXTS,
    ACCEPTED_IMAGE_EXTS,
    validate_image_bounds,
    validate_pdf_bounds,
)

logger = logging.getLogger(__name__)
SHARED_KEY_HEADER = "X-OCR-Service-Key"
_ENGINE_STATUS = {s.value for s in OcrServiceJobStatus}


class HasOcrServiceKey(BasePermission):
    """Gate on a shared secret header. Keys are provisioned out-of-band and
    shared internally (professors / the platform)."""

    message = f"Invalid or missing {SHARED_KEY_HEADER}."

    def has_permission(self, request, view):
        supplied = request.headers.get(SHARED_KEY_HEADER, "")
        for key in settings.OCR_SERVICE_SHARED_KEYS:
            if key and secrets.compare_digest(supplied, key):
                request.ocr_requester_label = hashlib.sha256(
                    key.encode("utf-8")
                ).hexdigest()
                return True
        return False


def _engine_url(path: str) -> str:
    return settings.OCR_ENGINE_URL.rstrip("/") + path


def _engine_headers() -> dict:
    return {"X-API-Key": settings.OCR_ENGINE_INTERNAL_KEY}


def _engine_timeout() -> tuple[int, int]:
    return (
        settings.OCR_ENGINE_CONNECT_TIMEOUT_SECONDS,
        settings.OCR_ENGINE_READ_TIMEOUT_SECONDS,
    )


def _sync_from_engine(job: OcrServiceJob) -> dict | None:
    """Pull the engine's current state for `job`, persist it, return the raw
    engine payload (or None if the engine is unreachable / lost the job)."""
    if not job.engine_job_id:
        return None
    try:
        r = requests.get(
            _engine_url(f"/v1/jobs/{job.engine_job_id}"),
            headers=_engine_headers(),
            timeout=_engine_timeout(),
        )
    except requests.RequestException:
        logger.exception("OCR engine unreachable for job %s", job.id)
        return None
    if r.status_code != 200:
        return None
    try:
        data = r.json()
    except ValueError:
        logger.warning("OCR engine returned invalid status JSON for job %s", job.id)
        return None
    if not isinstance(data, dict):
        return None
    engine_status = data.get("status")
    changed = []
    if engine_status in _ENGINE_STATUS and engine_status != job.status:
        job.status = engine_status
        changed.append("status")
    for field, key in (
        ("page_count", "pageCount"),
        ("processed_page_count", "processedPages"),
    ):
        val = data.get(key)
        if isinstance(val, int) and getattr(job, field) != val:
            setattr(job, field, val)
            changed.append(field)
    err = (data.get("error") or "")[:2000]
    if err and job.error_message != err:
        job.error_message = err
        changed.append("error_message")
    if changed:
        job.save(update_fields=[*changed, "updated_at"])
    return data


def _job_payload(job: OcrServiceJob) -> dict:
    return {
        "jobId": str(job.id),
        "status": job.status,
        "pageCount": job.page_count,
        "processedPages": job.processed_page_count,
        "documentName": job.document_name,
        "error": job.error_message or None,
    }


class OcrServiceCreateView(APIView):
    authentication_classes = []
    permission_classes = [HasOcrServiceKey]
    parser_classes = [MultiPartParser]
    throttle_classes = [OcrServiceUploadThrottle]

    def post(self, request):
        upload = request.FILES.get("file") or (request.FILES.getlist("files") or [None])[0]
        if upload is None:
            return Response({"error": "No file provided."}, status=status.HTTP_400_BAD_REQUEST)

        ext = Path(upload.name or "").suffix.lower()
        if ext not in ACCEPTED_EXTS:
            return Response(
                {"error": f"Unsupported file type: {upload.name}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            validate_total_upload_size(
                [upload],
                settings.OCR_SERVICE_MAX_UPLOAD_SIZE_BYTES,
                "OCR service",
            )
        except DRFValidationError as exc:
            return Response(exc.detail, status=status.HTTP_400_BAD_REQUEST)

        # Persist to a temp file so we can bounds-check (PDF page/dim caps guard
        # the shared GPU against bombs) and stream it to the engine.
        with tempfile.NamedTemporaryFile(suffix=ext, delete=True) as tmp:
            for chunk in upload.chunks():
                tmp.write(chunk)
            tmp.flush()
            tmp_path = Path(tmp.name)
            try:
                if ext == ".pdf":
                    validate_pdf_bounds(
                        tmp_path,
                        max_pages=settings.OCR_SERVICE_MAX_PAGES,
                        max_dim_px=settings.OCR_MAX_PAGE_PIXELS_PER_DIM,
                    )
                elif ext in ACCEPTED_IMAGE_EXTS:
                    validate_image_bounds(
                        tmp_path,
                        max_dim_px=settings.OCR_MAX_PAGE_PIXELS_PER_DIM,
                    )
            except ValueError as exc:
                return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

            job = OcrServiceJob.objects.create(
                document_name=(upload.name or "")[:255],
                requester_label=getattr(request, "ocr_requester_label", ""),
                status=OcrServiceJobStatus.QUEUED,
            )

            try:
                # Requests 2.34's runtime-checkable file protocol does not
                # recognize tempfile._TemporaryFileWrapper as readable. Open
                # the same path as a regular BufferedReader for multipart
                # encoding instead.
                with tmp_path.open("rb") as engine_upload:
                    r = requests.post(
                        _engine_url("/v1/jobs"),
                        files={
                            "file": (
                                upload.name,
                                engine_upload,
                                "application/octet-stream",
                            )
                        },
                        headers=_engine_headers(),
                        timeout=_engine_timeout(),
                    )
            except (requests.RequestException, OSError, TypeError):
                logger.exception("OCR engine submit failed for job %s", job.id)
                job.status = OcrServiceJobStatus.FAILED
                job.error_message = "OCR engine unreachable."
                job.save(update_fields=["status", "error_message", "updated_at"])
                return Response(
                    {"error": "OCR engine unavailable, try again later."},
                    status=status.HTTP_502_BAD_GATEWAY,
                )

        if r.status_code not in (200, 201):
            job.status = OcrServiceJobStatus.FAILED
            job.error_message = f"engine returned {r.status_code}"
            job.save(update_fields=["status", "error_message", "updated_at"])
            return Response(
                {"error": "OCR engine rejected the job."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        try:
            engine_payload = r.json()
        except ValueError:
            engine_payload = {}
        engine_job_id = (
            engine_payload.get("jobId") if isinstance(engine_payload, dict) else None
        )
        if not isinstance(engine_job_id, str) or not engine_job_id:
            job.status = OcrServiceJobStatus.FAILED
            job.error_message = "engine returned no job id"
            job.save(update_fields=["status", "error_message", "updated_at"])
            return Response(
                {"error": "OCR engine returned an invalid response."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        job.engine_job_id = engine_job_id
        job.status = OcrServiceJobStatus.PROCESSING
        job.save(update_fields=["engine_job_id", "status", "updated_at"])

        audit.log(
            "ocr_service.submitted",
            request=request,
            target=job,
            metadata={
                "job_id": str(job.id),
                "engine_job_id": job.engine_job_id,
                "document_name": job.document_name,
                "requester": job.requester_label,
            },
        )
        return Response(
            {"jobId": str(job.id), "status": job.status},
            status=status.HTTP_201_CREATED,
        )


class _JobScopedView(APIView):
    authentication_classes = []
    permission_classes = [HasOcrServiceKey]
    throttle_classes = [OcrServiceStatusThrottle]

    def get_job(self, request, job_id):
        return OcrServiceJob.objects.filter(
            id=job_id,
            requester_label=getattr(request, "ocr_requester_label", ""),
        ).first()


class OcrServiceStatusView(_JobScopedView):
    def get(self, request, job_id):
        job = self.get_job(request, job_id)
        if job is None:
            return Response({"error": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if job.status not in (OcrServiceJobStatus.READY, OcrServiceJobStatus.FAILED):
            _sync_from_engine(job)
        return Response(_job_payload(job))


class OcrServicePdfView(_JobScopedView):
    def get(self, request, job_id):
        job = self.get_job(request, job_id)
        if job is None:
            return Response({"error": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if job.status != OcrServiceJobStatus.READY:
            _sync_from_engine(job)
        if job.status != OcrServiceJobStatus.READY:
            return Response(
                {"error": "Not ready.", "status": job.status},
                status=status.HTTP_409_CONFLICT,
            )
        return self._proxy(job, "/pdf", "application/pdf", "searchable.pdf")

    def _proxy(self, job, suffix, content_type, filename):
        try:
            r = requests.get(
                _engine_url(f"/v1/jobs/{job.engine_job_id}{suffix}"),
                headers=_engine_headers(),
                stream=True,
                timeout=_engine_timeout(),
            )
        except requests.RequestException:
            logger.exception("OCR engine fetch failed for job %s", job.id)
            return Response(
                {"error": "OCR engine unavailable."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        if r.status_code != 200:
            return Response(
                {"error": "Artifact not available."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        resp = StreamingHttpResponse(
            r.iter_content(chunk_size=8192), content_type=content_type
        )
        resp["Content-Disposition"] = f'attachment; filename="{filename}"'
        return resp


class OcrServiceJsonView(OcrServicePdfView):
    def get(self, request, job_id):
        job = self.get_job(request, job_id)
        if job is None:
            return Response({"error": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if job.status != OcrServiceJobStatus.READY:
            _sync_from_engine(job)
        if job.status != OcrServiceJobStatus.READY:
            return Response(
                {"error": "Not ready.", "status": job.status},
                status=status.HTTP_409_CONFLICT,
            )
        return self._proxy(job, "/json", "application/json", "result.json")
