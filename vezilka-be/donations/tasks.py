import json
import logging
import math
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path

import pymupdf as fitz
from billiard.exceptions import WorkerLostError
from celery import shared_task
from celery.signals import task_failure
from django.conf import settings
from django.db.models import F
from django.utils import timezone

import audit

from vezilka_data_donations.email import TRANSIENT_EMAIL_ERRORS

from .choices import (
    OCRSubmissionStatus,
    ScannedTextCheckStatus,
    ScannedTextDocumentStatus,
)
from .emails import send_donations_email, send_ocr_completion_email
from .models import OCRSubmission, ScannedTextCheck, ScannedTextDocument
from .ocr_engine_client import recognize_page as recognize_remote_page
from .ocr_scripts.hocr_to_json import hocr_to_json
from .ocr_scripts.json_to_searchable_pdf import json_to_searchable_pdf as build_searchable_page_pdf
from .ocr_scripts.tesseract_flow import (
    TesseractTimeout,
    letterbox_image,
    tesseract_debug_hocr,
)


logger = logging.getLogger(__name__)


# Statuses past which OCR pipeline tasks must no-op. Idempotent guard for
# CELERY_TASK_ACKS_LATE=True redelivery: a worker crash between status
# advance and broker ack will redeliver; without this guard a redelivered
# task would re-OCR work the user has already finalised or cancelled.
TERMINAL_STATUSES = frozenset(
    {
        OCRSubmissionStatus.CANCELLED,
        OCRSubmissionStatus.READY,
        OCRSubmissionStatus.EDITED,
        OCRSubmissionStatus.COMPLETED,
        OCRSubmissionStatus.FAILED,
    }
)

# Task names routed to the `ocr` queue (see celery.py task_routes).
# Used by the task_failure signal handler to filter for OCR-only failures.
OCR_TASK_NAMES = frozenset(
    {
        "donations.tasks.prepare_ocr_submission",
        "donations.tasks.ocr_page_batch",
        "donations.tasks.finalize_ocr_submission",
    }
)


class OCRJobCancelled(Exception):
    """Raised inside an OCR task when the submission has been flipped to
    CANCELLED while the task was mid-loop. Caught silently - the
    cancel path already set the row's status."""


# ─── Helpers ─────────────────────────────────────────────────────────────


def _is_submission_cancelled(submission_id) -> bool:
    return OCRSubmission.objects.filter(
        id=submission_id,
        status=OCRSubmissionStatus.CANCELLED,
    ).exists()


def _raise_if_cancelled(submission_id) -> None:
    if _is_submission_cancelled(submission_id):
        raise OCRJobCancelled(f"OCR submission {submission_id} was cancelled")


def _resolve_tesseract_language(language: str) -> str:
    # Run both Macedonian (Cyrillic) and English (Latin) language models
    # together so a single pass handles Cyrillic, Latin, and mixed-script
    # pages. The user-facing radio that asked donors to pre-classify their
    # document was removed in this commit - most donors don't know which
    # to pick and many real-world documents are mixed-script anyway.
    # `language` is kept in the signature for callsite + audit-log
    # compatibility but ignored.
    return "mkd+eng"


def _submission_dir(submission_id) -> Path:
    return Path(settings.MEDIA_ROOT) / "ocr_submissions" / str(submission_id)


def _pages_dir(submission_id) -> Path:
    return _submission_dir(submission_id) / "pages"


def _page_paths(submission_id, page_idx: int) -> dict[str, Path]:
    """File-layout convention for a single page. 0-indexed `page_idx`."""
    base = _pages_dir(submission_id)
    page_num = page_idx + 1
    return {
        "raw": base / f"page_{page_num}.png",
        "standardized": base / f"page_{page_num}_standard.png",
        "hocr_stem": base / f"page_{page_num}_standard",
        "hocr": base / f"page_{page_num}_standard.hocr",
        "json": base / f"page_{page_num}.json",
    }


def _preview_pdf_path(submission_id) -> Path:
    return _submission_dir(submission_id) / "preview.pdf"


def _final_pdf_path(submission_id) -> Path:
    return _submission_dir(submission_id) / "final_searchable.pdf"


def _batch_index_for_end(end: int, total_pages: int) -> int:
    """Number of fully-completed batches when the next page to process is `end`.
    Monotonic in `end`; FE relies on completed_batch_count being non-decreasing.
    """
    first_batch = max(1, int(settings.OCR_FIRST_BATCH_SIZE))
    normal_batch = max(1, int(settings.OCR_BATCH_SIZE))
    if end <= 0:
        return 0
    if end <= first_batch:
        return 1
    return 1 + math.ceil((end - first_batch) / normal_batch)


def _expected_total_batches(total_pages: int) -> int:
    if total_pages <= 0:
        return 1
    first_batch = max(1, int(settings.OCR_FIRST_BATCH_SIZE))
    normal_batch = max(1, int(settings.OCR_BATCH_SIZE))
    if total_pages <= first_batch:
        return 1
    return 1 + math.ceil((total_pages - first_batch) / normal_batch)


def _mark_failed(submission_id, message: str, *, task_id=None, stage=None) -> None:
    """Single funnel for transitioning a submission to FAILED. Truncates
    the message for the TextField and emits one audit event with the
    full payload."""
    truncated = (message or "")[:5000]
    OCRSubmission.objects.filter(id=submission_id).update(
        status=OCRSubmissionStatus.FAILED,
        error_message=truncated,
    )
    failed = OCRSubmission.objects.filter(id=submission_id).first()
    if failed is None:
        return
    audit.log(
        "ocr.failed",
        actor=failed.owner,
        target=failed,
        metadata={
            "submission_id": str(submission_id),
            "page_count": failed.page_count,
            "celery_task_id": task_id,
            "stage": stage,
            "error": truncated,
        },
        success=False,
    )


def _append_pages_to_preview_pdf(
    preview_path: Path, image_paths: list[Path]
) -> None:
    """Append `image_paths` to the streaming preview PDF.

    Two invariants matter here:

    1. Peak RAM is O(batch_size pages), not O(submission_size pages).
       The prior `_refresh_preview_pdf` opened every accumulated PNG
       into PIL on each batch boundary and OOM'd the worker at ~60
       pages on the old 2 GiB cgroup cap.

    2. The preview PDF stays small even at hundreds of pages. PyMuPDF's
       `insert_image(filename=...)` with a 2480×3508 RGB PNG embeds the
       decoded raster - 26 MiB per page → 1.28 GiB at 49 pages, which
       blows up disk and times out FileResponse on the gunicorn worker.
       We pre-encode each page as JPEG at half the standardised
       resolution (1240×1754 ≈ A4 @ 150 DPI) before insert; that's
       plenty for an on-screen preview and yields ~100-300 KiB per
       page, ~10-15 MiB for a 300-page job.
    """
    if not image_paths:
        return
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    if preview_path.exists():
        doc = fitz.open(str(preview_path))
    else:
        doc = fitz.open()
    try:
        for image_path in image_paths:
            import io as _io
            from PIL import Image as _Image

            img = _Image.open(image_path).convert("RGB")
            try:
                img.thumbnail((1240, 1754), _Image.Resampling.LANCZOS)
                width, height = img.size
                buf = _io.BytesIO()
                img.save(buf, format="JPEG", quality=70, optimize=True)
            finally:
                img.close()
            jpeg_bytes = buf.getvalue()
            # Page size in points at the downsampled-effective 150 DPI so
            # the rendered preview matches the original physical dimensions.
            page_w_pt = width * 72.0 / 150
            page_h_pt = height * 72.0 / 150
            page = doc.new_page(width=page_w_pt, height=page_h_pt)
            page.insert_image(page.rect, stream=jpeg_bytes)
        # Atomic replace so an in-flight FE GET never sees a torn PDF.
        tmp_path = preview_path.with_suffix(".tmp.pdf")
        doc.save(str(tmp_path))
    finally:
        doc.close()
    tmp_path.replace(preview_path)


def aggregate_partial_ocr_json(submission_id, total_pages: int) -> dict | None:
    """Read per-page JSON files for `submission_id` and return them in
    page-number order. Used by the status endpoint to surface incremental
    OCR results to the FE while the submission is still PROCESSING -
    `latest_ocr_json` itself is only written at finalize, so without this
    the FE would see empty `partialJson` until status flips to READY.

    Returns None if no pages are on disk yet. Stops at the first gap so
    the FE always sees a sequential prefix (its mergePartialPages relies
    on length monotonicity, OCRPage.jsx:123-125).
    """
    pages_dir = _pages_dir(submission_id)
    if not pages_dir.exists():
        return None
    pages = []
    for page_idx in range(total_pages):
        json_path = pages_dir / f"page_{page_idx + 1}.json"
        if not json_path.exists():
            break
        try:
            with open(json_path, encoding="utf-8") as f:
                pages.append(json.load(f))
        except (OSError, json.JSONDecodeError):
            break
    if not pages:
        return None
    return {"pageCount": total_pages, "pages": pages}


def _queue_ocr_completion_email_once(submission_id) -> None:
    submission = OCRSubmission.objects.filter(id=submission_id).first()
    if (
        not submission
        or not submission.notification_email
        or submission.status == OCRSubmissionStatus.CANCELLED
    ):
        return

    claimed_at = timezone.now()
    claimed = OCRSubmission.objects.filter(
        id=submission_id,
        completion_email_sent_at__isnull=True,
    ).update(completion_email_sent_at=claimed_at)
    if not claimed:
        return

    try:
        send_ocr_completion_email_task.delay(
            to_email=submission.notification_email,
            context={
                "job_id": str(submission.id),
                "page_count": submission.page_count,
            },
        )
    except Exception:
        OCRSubmission.objects.filter(
            id=submission_id,
            completion_email_sent_at=claimed_at,
        ).update(completion_email_sent_at=None)
        logger.exception(
            "Failed to queue OCR completion email for submission %s",
            submission_id,
        )


# ─── Pipeline tasks ──────────────────────────────────────────────────────


@shared_task(bind=True)
def prepare_ocr_submission(
    self,
    submission_id: str,
    source_paths: list[str],
    language: str,
):
    """Probe the upload to set page_count, then enqueue the first batch.

    `source_paths` is either:
      - `[<one_pdf_path>]` - PDF upload; we open once to read page_count
        and pass the path through the batch chain so per-batch tasks can
        rasterise on demand.
      - `[<image1>, <image2>, ...]` - one-or-more image upload; we copy
        each into pages/page_N.png so the batch task can find them
        without knowing the original upload path.

    Mixed uploads (PDF + images in one submission) aren't reachable: the
    upload view's extension allowlist excludes that combination.

    No rasterising up front - disk pressure scales with active work,
    not pending work. Idempotent on terminal-state submissions.
    """
    try:
        submission = OCRSubmission.objects.get(id=submission_id)
        if submission.status in TERMINAL_STATUSES:
            logger.info(
                "Skipping OCR prep for %s in terminal/post-task state %s",
                submission_id,
                submission.status,
            )
            return

        paths = [Path(p) for p in source_paths]
        if not paths:
            raise ValueError(f"prepare_ocr_submission: no source paths for {submission_id}")

        pages_dir = _pages_dir(submission_id)
        pages_dir.mkdir(parents=True, exist_ok=True)

        is_single_pdf = len(paths) == 1 and paths[0].suffix.lower() == ".pdf"

        if is_single_pdf:
            with fitz.open(str(paths[0])) as doc:
                total_pages = doc.page_count
            pdf_path_arg: str | None = str(paths[0])
        else:
            total_pages = len(paths)
            for i, src in enumerate(paths):
                dst = pages_dir / f"page_{i + 1}.png"
                if not dst.exists():
                    shutil.copyfile(str(src), str(dst))
            pdf_path_arg = None

        first_batch_size = max(1, int(settings.OCR_FIRST_BATCH_SIZE))
        first_end = min(first_batch_size, total_pages)

        OCRSubmission.objects.filter(id=submission_id).update(
            page_count=total_pages,
            total_batch_count=_expected_total_batches(total_pages),
            processed_page_count=0,
            completed_batch_count=0,
        )

        next_task = ocr_page_batch.apply_async(
            args=[submission_id, 0, first_end, language, pdf_path_arg],
            priority=int(settings.OCR_FIRST_BATCH_PRIORITY),
        )
        OCRSubmission.objects.filter(id=submission_id).update(
            celery_task_id=next_task.id
        )

    except OCRJobCancelled:
        logger.info("OCR prep cancelled for submission %s", submission_id)
        return

    except Exception as exc:
        if _is_submission_cancelled(submission_id):
            return
        _mark_failed(
            submission_id,
            f"prepare: {exc}",
            task_id=self.request.id,
            stage="prep",
        )
        raise self.retry(exc=exc, countdown=5, max_retries=2)


@shared_task(bind=True)
def ocr_page_batch(
    self,
    submission_id: str,
    start: int,
    end: int,
    language: str,
    source_pdf_path: str | None = None,
):
    """OCR pages [start, end) of a submission, then chain into the next
    batch or finalize. The unit of scheduling - small enough that a new
    submission's first batch can preempt a large job's in-flight batch
    within ~10s, even with 10 workers pinned.

    Per-page idempotent: if pages/page_N.json exists, that page is
    skipped - so a redelivered batch after worker crash never re-OCRs
    already-completed work.
    """
    try:
        submission = OCRSubmission.objects.get(id=submission_id)
        if submission.status in TERMINAL_STATUSES:
            logger.info(
                "Skipping OCR batch for %s in terminal state %s",
                submission_id,
                submission.status,
            )
            return

        resolved_language = _resolve_tesseract_language(language)
        tess_timeout = float(settings.OCR_TESSERACT_TIMEOUT_SECONDS)
        total_pages = submission.page_count
        end = min(end, total_pages)
        if end <= start:
            return

        pages_dir = _pages_dir(submission_id)
        pages_dir.mkdir(parents=True, exist_ok=True)
        preview_path = _preview_pdf_path(submission_id)
        preview_rel = str(preview_path.relative_to(settings.MEDIA_ROOT))

        # Open the source PDF once per batch (not per page) to amortise
        # the fitz.open cost. Only needed if the batch contains a page
        # that hasn't been rasterised yet.
        pdf_doc = None
        if source_pdf_path:
            need_rasterise = any(
                not _page_paths(submission_id, idx)["raw"].exists()
                for idx in range(start, end)
            )
            if need_rasterise:
                pdf_doc = fitz.open(source_pdf_path)

        standardized_in_batch: list[Path] = []
        try:
            for page_idx in range(start, end):
                _raise_if_cancelled(submission_id)
                paths = _page_paths(submission_id, page_idx)

                if paths["json"].exists():
                    # Already OCR'd on a prior delivery, which also
                    # appended this page to preview.pdf. Don't re-append
                    # - that would duplicate pages in the preview each
                    # redelivery. Worst case: a worker that crashed
                    # mid-batch between JSON write and preview save
                    # leaves the preview short by up to one batch's
                    # worth of pages, which the FE recovers from on the
                    # next batch boundary's preview refresh.
                    continue

                if not paths["raw"].exists():
                    if pdf_doc is None:
                        raise FileNotFoundError(
                            f"raw page {page_idx + 1} missing and no source PDF available"
                        )
                    page = pdf_doc[page_idx]
                    mat = fitz.Matrix(300 / 72, 300 / 72)
                    pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB)
                    pix.save(str(paths["raw"]))
                    pix = None

                if not paths["standardized"].exists():
                    pil_img, _, _, _ = letterbox_image(
                        str(paths["raw"]), 2480, 3508
                    )
                    pil_img.save(str(paths["standardized"]))

                if settings.OCR_RECOGNITION_BACKEND == "remote":
                    page_json = recognize_remote_page(
                        paths["standardized"],
                        page_number=page_idx + 1,
                        check_cancelled=lambda: _raise_if_cancelled(
                            submission_id
                        )
                    )
                else:
                    if not paths["hocr"].exists():
                        try:
                            tesseract_debug_hocr(
                                str(paths["standardized"]),
                                str(paths["hocr_stem"]),
                                lang=resolved_language,
                                dpi=300,
                                psm=6,
                                oem=1,
                                timeout=tess_timeout,
                            )
                        except TesseractTimeout as exc:
                            _mark_failed(
                                submission_id,
                                f"tesseract timeout on page {page_idx + 1}: {exc}",
                                task_id=self.request.id,
                                stage="ocr",
                            )
                            return

                    page_json = hocr_to_json(str(paths["hocr"]))
                    page_json["page"] = page_idx + 1

                with open(paths["json"], "w", encoding="utf-8") as f:
                    json.dump(page_json, f, ensure_ascii=False)

                # Reclaim disk: raw PNG isn't needed past standardise;
                # hOCR isn't needed past JSON parse. Keep .standardized
                # (used by preview + final PDF build) and .json (the
                # source-of-truth Tesseract output).
                for stale in (paths["raw"], paths["hocr"]):
                    try:
                        stale.unlink(missing_ok=True)
                    except OSError:
                        pass

                standardized_in_batch.append(paths["standardized"])

                # QuerySet.update() bypasses auto_now, so we set updated_at
                # explicitly. The janitor reaps PROCESSING rows past
                # OCR_JANITOR_STUCK_AGE_SECONDS - touching this every page
                # keeps actively-progressing jobs out of the reap window.
                OCRSubmission.objects.filter(id=submission_id).update(
                    processed_page_count=F("processed_page_count") + 1,
                    updated_at=timezone.now(),
                )
        finally:
            if pdf_doc is not None:
                pdf_doc.close()

        # Per-batch preview append. Peak RAM = O(batch_size) not O(total).
        if standardized_in_batch:
            _append_pages_to_preview_pdf(preview_path, standardized_in_batch)

        # Snapshot the per-page JSON aggregate into `initial_ocr_json`
        # (the canonical worker output) so the FE status poll can read
        # partial progress with a single indexed DB query instead of
        # opening N JSON files from disk per poll - the previous
        # disk-fanout-on-every-poll path pinned gunicorn workers under
        # the FE's 2 s polling and the whole site (admin included)
        # stopped responding until the pool drained.
        #
        # Important: we never touch `latest_ocr_json` here. That field
        # belongs exclusively to the FE - it's whatever the user
        # PATCHed via OCRUpdateView and may contain in-progress edits
        # to pages we've already produced. Status reads merge
        # latest+initial per-page so user edits win where they exist.
        partial = aggregate_partial_ocr_json(submission_id, end) or {
            "pageCount": total_pages,
            "pages": [],
        }
        partial["pageCount"] = total_pages

        OCRSubmission.objects.filter(id=submission_id).update(
            preview_pdf=preview_rel,
            completed_batch_count=_batch_index_for_end(end, total_pages),
            initial_ocr_json=partial,
            updated_at=timezone.now(),
        )

        # Chain: next batch at normal priority, or finalize if done.
        if end < total_pages:
            normal_batch = max(1, int(settings.OCR_BATCH_SIZE))
            next_start = end
            next_end = min(end + normal_batch, total_pages)
            next_task = ocr_page_batch.apply_async(
                args=[
                    submission_id,
                    next_start,
                    next_end,
                    language,
                    source_pdf_path,
                ],
                priority=int(settings.OCR_NORMAL_PRIORITY),
            )
            OCRSubmission.objects.filter(id=submission_id).update(
                celery_task_id=next_task.id
            )
        else:
            fin_task = finalize_ocr_submission.apply_async(
                args=[submission_id],
                priority=int(settings.OCR_NORMAL_PRIORITY),
            )
            OCRSubmission.objects.filter(id=submission_id).update(
                celery_task_id=fin_task.id
            )

    except OCRJobCancelled:
        logger.info("OCR batch cancelled for submission %s", submission_id)
        return

    except Exception as exc:
        if _is_submission_cancelled(submission_id):
            return
        max_retries = 2
        if self.request.retries >= max_retries:
            _mark_failed(
                submission_id,
                f"batch {start}-{end}: {exc}",
                task_id=self.request.id,
                stage="ocr",
            )
        else:
            logger.warning(
                "Retrying OCR batch %s-%s for %s after error: %s",
                start,
                end,
                submission_id,
                exc,
            )
        raise self.retry(exc=exc, countdown=5, max_retries=max_retries)


@shared_task(bind=True)
def finalize_ocr_submission(self, submission_id: str):
    """All pages OCR'd; concat per-page JSONs into the canonical
    latest_ocr_json blob (single DB write), build the searchable PDF
    incrementally, flip status to READY, queue the completion email.

    If a per-page JSON file is missing, raise so Celery's retry can
    re-enqueue the missing pages via a fresh batch task chain. This
    shouldn't happen in normal operation - every successful ocr_page_batch
    writes its page JSONs before chaining."""
    try:
        submission = OCRSubmission.objects.get(id=submission_id)
        if submission.status in TERMINAL_STATUSES:
            logger.info(
                "Skipping finalize for %s in terminal state %s",
                submission_id,
                submission.status,
            )
            return

        total_pages = submission.page_count
        pages_dir = _pages_dir(submission_id)

        all_pages = []
        for page_idx in range(total_pages):
            json_path = pages_dir / f"page_{page_idx + 1}.json"
            if not json_path.exists():
                raise FileNotFoundError(
                    f"missing page {page_idx + 1} json at finalize for {submission_id}"
                )
            with open(json_path, encoding="utf-8") as f:
                all_pages.append(json.load(f))

        ocr_result = {"pageCount": total_pages, "pages": all_pages}

        _build_final_searchable_pdf(submission_id, all_pages, pages_dir)

        # Snapshot standardised image paths in NUMERIC page order. Do
        # NOT sort the result: `sorted()` on strings would order them
        # lexicographically (page_1, page_10, page_11, …, page_2,
        # page_20, …) and OCRSubmitView would then zip those mis-ordered
        # paths against the correctly-ordered per-page JSON, producing
        # a final PDF where page N's text is overlaid on page M's image.
        # `range()` already gives us numeric order; preserve it.
        standardised_paths = [
            str(pages_dir / f"page_{i + 1}_standard.png")
            for i in range(total_pages)
        ]

        # Do NOT overwrite latest_ocr_json here. If the user PATCHed
        # any edits while OCR was running, latest holds those pages and
        # the read-side merge in OCRStatusView preserves them while
        # filling in any pages the user hadn't yet seen from
        # initial_ocr_json. Overwriting latest at finalize would silently
        # discard in-flight edits the moment the worker finished.
        OCRSubmission.objects.filter(id=submission_id).update(
            status=OCRSubmissionStatus.READY,
            initial_ocr_json=ocr_result,
            preprocessed_images=standardised_paths,
            processed_page_count=total_pages,
            completed_batch_count=_expected_total_batches(total_pages),
            total_batch_count=_expected_total_batches(total_pages),
        )

        submission.refresh_from_db()
        audit.log(
            "ocr.completed",
            actor=submission.owner,
            target=submission,
            metadata={
                "submission_id": str(submission_id),
                "page_count": total_pages,
                "celery_task_id": self.request.id,
            },
        )
        _queue_ocr_completion_email_once(submission_id)

    except OCRJobCancelled:
        logger.info("Finalize cancelled for submission %s", submission_id)
        return

    except Exception as exc:
        if _is_submission_cancelled(submission_id):
            return
        _mark_failed(
            submission_id,
            f"finalize: {exc}",
            task_id=self.request.id,
            stage="finalize",
        )
        raise self.retry(exc=exc, countdown=5, max_retries=2)


def _build_final_searchable_pdf(
    submission_id, all_pages: list[dict], pages_dir: Path
) -> None:
    """Build the searchable PDF from the per-page JSON + standardised
    image pairs. Per-page ReportLab build then a fitz merge - matches the
    old OCRSubmitView synchronous build, but here it's pre-built so the
    submit endpoint can serve the cached file instantly for unedited
    submissions."""
    out_pdf = _final_pdf_path(submission_id)
    out_pdf.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=f"ocr_final_{submission_id}_") as tmpdir:
        tmpdir_path = Path(tmpdir)
        page_pdfs: list[Path] = []
        for page_idx, page_json in enumerate(all_pages):
            image_path = pages_dir / f"page_{page_idx + 1}_standard.png"
            page_pdf = tmpdir_path / f"page_{page_idx + 1}.pdf"
            json_tmp = tmpdir_path / f"page_{page_idx + 1}.json"
            with open(json_tmp, "w", encoding="utf-8") as f:
                json.dump(page_json, f, ensure_ascii=False)
            build_searchable_page_pdf(str(json_tmp), str(image_path), str(page_pdf))
            page_pdfs.append(page_pdf)

        if len(page_pdfs) == 1:
            shutil.copyfile(str(page_pdfs[0]), str(out_pdf))
        else:
            merged = fitz.open()
            try:
                for p in page_pdfs:
                    with fitz.open(str(p)) as part:
                        merged.insert_pdf(part)
                merged.save(str(out_pdf))
            finally:
                merged.close()


# ─── Failure recovery ────────────────────────────────────────────────────


@task_failure.connect
def _ocr_task_failure_handler(
    sender=None,
    task_id=None,
    exception=None,
    args=None,
    **kwargs,
):
    """Celery fires task_failure on the main worker process after a task
    dies, including WorkerLostError (SIGKILL/OOM). Without this, an OOM
    that kills the worker process never runs the task's Python except
    branch - the row stays PROCESSING until the janitor reaps it (up to
    OCR_JANITOR_STUCK_AGE_SECONDS later).

    Only acts on WorkerLostError; ordinary task failures already flip
    the row in their own except branch via _mark_failed."""
    if sender is None or getattr(sender, "name", None) not in OCR_TASK_NAMES:
        return
    if not isinstance(exception, WorkerLostError):
        return
    if not args:
        return
    submission_id = args[0]
    try:
        _mark_failed(
            submission_id,
            f"worker lost mid-task ({exception})",
            task_id=task_id,
            stage="worker_lost",
        )
    except Exception:
        logger.exception(
            "task_failure handler failed for submission %s", submission_id
        )


@shared_task
def mark_stale_processing_failed() -> int:
    """Beat-scheduled janitor. Catches PROCESSING rows that no task
    will advance - past CELERY_TASK_TIME_LIMIT means either the
    WorkerLostError handler missed (worker crashed before signal could
    fire), or the row was orphaned by a pre-fix bug.

    Returns the number of rows flipped to FAILED."""
    stuck_age = int(settings.OCR_JANITOR_STUCK_AGE_SECONDS)
    cutoff = timezone.now() - timedelta(seconds=stuck_age)
    qs = OCRSubmission.objects.filter(
        status=OCRSubmissionStatus.PROCESSING,
        updated_at__lt=cutoff,
    )
    count = 0
    for sub in qs:
        _mark_failed(
            sub.id,
            f"janitor reaped: PROCESSING since {sub.updated_at.isoformat()} (> {stuck_age}s)",
            stage="janitor",
        )
        count += 1
    if count:
        logger.info("ocr janitor: marked %d stale PROCESSING rows as FAILED", count)
    return count


@shared_task
def cleanup_ocr_intermediates() -> int:
    """Daily disk hygiene. For submissions reaped to FAILED/CANCELLED
    or COMPLETED-and-aged, drop on-disk intermediates while keeping the
    final searchable PDF for the configured download retention window.

    Returns the number of submission directories cleaned."""
    retention_days = max(1, int(settings.OCR_INTERMEDIATE_RETENTION_DAYS))
    cutoff = timezone.now() - timedelta(days=retention_days)
    cleaned = 0

    # COMPLETED: keep final_searchable.pdf, drop pages/* and preview.pdf
    qs_done = OCRSubmission.objects.filter(
        status=OCRSubmissionStatus.COMPLETED,
        updated_at__lt=cutoff,
    )
    for sub in qs_done:
        sub_dir = _submission_dir(sub.id)
        for victim in (sub_dir / "pages", sub_dir / "uploads"):
            if victim.exists():
                shutil.rmtree(victim, ignore_errors=True)
        preview = _preview_pdf_path(sub.id)
        if preview.exists():
            try:
                preview.unlink()
            except OSError:
                pass
        cleaned += 1

    # FAILED / CANCELLED: drop the whole submission directory after the
    # retention window - no recovery path remains.
    qs_dead = OCRSubmission.objects.filter(
        status__in=(OCRSubmissionStatus.FAILED, OCRSubmissionStatus.CANCELLED),
        updated_at__lt=cutoff,
    )
    for sub in qs_dead:
        sub_dir = _submission_dir(sub.id)
        if sub_dir.exists():
            shutil.rmtree(sub_dir, ignore_errors=True)
            cleaned += 1

    if cleaned:
        logger.info("ocr cleanup: pruned %d submission dirs", cleaned)
    return cleaned


# ─── Email tasks (unchanged) ─────────────────────────────────────────────


@shared_task(
    autoretry_for=TRANSIENT_EMAIL_ERRORS,
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=3,
)
def send_donations_email_task(
    to_email: str,
    subject_template: str,
    body_template: str,
    context: dict | None = None,
) -> int:
    return send_donations_email(
        to_email=to_email,
        subject_template=subject_template,
        body_template=body_template,
        context=context,
    )


@shared_task(
    autoretry_for=TRANSIENT_EMAIL_ERRORS,
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=3,
)
def send_ocr_completion_email_task(
    to_email: str,
    context: dict | None = None,
) -> int:
    return send_ocr_completion_email(
        to_email=to_email,
        context=context,
    )


# ─── Scanned-text review pool ────────────────────────────────────────────


def _scanned_text_doc_dir(doc_id) -> Path:
    return Path(settings.MEDIA_ROOT) / "scanned_text_pool" / "pages" / str(doc_id)


@shared_task(bind=True)
def prepare_scanned_text_document(self, document_id: str):
    """Rasterise every page of an admin-uploaded PDF, run Tesseract in
    combined mkd+eng mode, store per-page JSON + letterboxed PNGs, then
    flip status to READY. Run by the admin save_model hook on
    ScannedTextDocument creation.

    Unlike the live OCR pipeline this is non-batched - the admin doesn't
    need a progress UI and the documents are bounded by an admin-only
    upload form. Idempotent on terminal-state rows (READY/ARCHIVED/FAILED).
    """
    from .ocr_scripts.hocr_to_json import hocr_to_json as _hocr_to_json
    from .ocr_scripts.tesseract_flow import (
        letterbox_image as _letterbox_image,
        tesseract_debug_hocr as _tesseract_debug_hocr,
        TesseractTimeout as _TesseractTimeout,
    )

    try:
        document = ScannedTextDocument.objects.get(id=document_id)
        if document.status in {
            ScannedTextDocumentStatus.READY,
            ScannedTextDocumentStatus.ARCHIVED,
            ScannedTextDocumentStatus.FAILED,
        }:
            logger.info(
                "Skipping scanned-text prep for %s in terminal state %s",
                document_id,
                document.status,
            )
            return

        if not document.source_file:
            raise ValueError("ScannedTextDocument has no source_file")

        source_path = Path(document.source_file.path)
        if not source_path.is_file():
            raise FileNotFoundError(f"Source PDF missing on disk: {source_path}")

        pages_dir = _scanned_text_doc_dir(document_id)
        pages_dir.mkdir(parents=True, exist_ok=True)

        tess_timeout = float(settings.OCR_TESSERACT_TIMEOUT_SECONDS)
        language = _resolve_tesseract_language("scanned-text-pool")

        with fitz.open(str(source_path)) as pdf_doc:
            total_pages = pdf_doc.page_count
            preprocessed_paths: list[str] = []
            initial_pages: list[dict] = []
            for page_idx in range(total_pages):
                raw_path = pages_dir / f"page_{page_idx + 1}.png"
                standardized_path = pages_dir / f"page_{page_idx + 1}_standard.png"
                hocr_stem = pages_dir / f"page_{page_idx + 1}_standard"
                hocr_path = pages_dir / f"page_{page_idx + 1}_standard.hocr"

                if not raw_path.exists():
                    page = pdf_doc[page_idx]
                    mat = fitz.Matrix(300 / 72, 300 / 72)
                    pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB)
                    pix.save(str(raw_path))
                    pix = None

                if not standardized_path.exists():
                    pil_img, _, _, _ = _letterbox_image(
                        str(raw_path), 2480, 3508
                    )
                    pil_img.save(str(standardized_path))

                if not hocr_path.exists():
                    try:
                        _tesseract_debug_hocr(
                            str(standardized_path),
                            str(hocr_stem),
                            lang=language,
                            dpi=300,
                            psm=6,
                            oem=1,
                            timeout=tess_timeout,
                        )
                    except _TesseractTimeout as exc:
                        raise RuntimeError(
                            f"tesseract timeout on page {page_idx + 1}: {exc}"
                        )

                page_json = _hocr_to_json(str(hocr_path))
                page_json["page"] = page_idx + 1
                initial_pages.append(page_json)

                # Reclaim disk: raw PNG + hOCR aren't needed past parse.
                # standardized PNG stays - the FE needs it for the
                # check-only editor's page rendering.
                for stale in (raw_path, hocr_path):
                    try:
                        stale.unlink(missing_ok=True)
                    except OSError:
                        pass

                # Store the media-relative path so the FE can build a
                # URL via the gated /api/check-scanned/.../pages/N/
                # image route below.
                preprocessed_paths.append(
                    str(standardized_path.relative_to(settings.MEDIA_ROOT))
                )

        ScannedTextDocument.objects.filter(id=document_id).update(
            page_count=total_pages,
            preprocessed_images=preprocessed_paths,
            initial_ocr_json={
                "pageCount": total_pages,
                "pages": initial_pages,
            },
            status=ScannedTextDocumentStatus.READY,
            error_message=None,
            updated_at=timezone.now(),
        )

        audit.log(
            "scanned_text_document.prepared",
            target=document,
            metadata={
                "document_id": str(document_id),
                "page_count": total_pages,
            },
        )

    except Exception as exc:
        logger.exception(
            "prepare_scanned_text_document failed for %s", document_id
        )
        ScannedTextDocument.objects.filter(id=document_id).update(
            status=ScannedTextDocumentStatus.FAILED,
            error_message=str(exc)[:2048],
            updated_at=timezone.now(),
        )
        raise self.retry(exc=exc, countdown=10, max_retries=1)


@shared_task
def expire_stale_scanned_text_claims() -> int:
    """Beat-scheduled janitor for scanned-text claims past their TTL.
    Flips ACTIVE → EXPIRED and releases the claimed pages back onto
    the parent document. Returns the number of expired claims.
    """
    from django.db import transaction as _txn

    now = timezone.now()
    stale = ScannedTextCheck.objects.filter(
        status=ScannedTextCheckStatus.ACTIVE,
        expires_at__lt=now,
    ).select_related("document")

    expired_count = 0
    for claim in stale:
        try:
            with _txn.atomic():
                # Re-lock the document row before we mutate its array.
                document = ScannedTextDocument.objects.select_for_update().get(
                    pk=claim.document_id
                )
                released = set(claim.claimed_page_indices or [])
                document.claimed_page_indices = [
                    idx for idx in document.claimed_page_indices
                    if idx not in released
                ]
                document.save(update_fields=["claimed_page_indices", "updated_at"])

                ScannedTextCheck.objects.filter(
                    pk=claim.pk,
                    status=ScannedTextCheckStatus.ACTIVE,
                ).update(
                    status=ScannedTextCheckStatus.EXPIRED,
                    updated_at=now,
                )
                expired_count += 1
        except Exception:
            logger.exception(
                "Failed to expire scanned-text claim %s", claim.pk
            )

    if expired_count:
        logger.info(
            "scanned-text janitor: expired %d stale claims", expired_count
        )
    return expired_count

