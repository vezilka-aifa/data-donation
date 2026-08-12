"""Per-type cleanup for owner-initiated submission deletion.

Each helper removes the stored files / releases the side-effects for one
submission type. The row itself is deleted by the caller
(MySubmissionDeleteView) inside a transaction, and the owner's leaderboard
points are recalculated afterwards. Disk operations are best-effort - a
missing file must never block the delete. The scanned-text page release
relies on the caller already being inside a transaction (select_for_update).
"""

import logging
import shutil
from pathlib import Path

from celery import current_app
from django.conf import settings

from .choices import OCRSubmissionStatus, ScannedTextCheckStatus
from .models import ScannedTextDocument

logger = logging.getLogger(__name__)


def _delete_file_field(field) -> None:
    if not field:
        return
    try:
        field.delete(save=False)
    except Exception:
        logger.warning(
            "Failed to delete stored file %r during submission delete",
            getattr(field, "name", "?"),
            exc_info=True,
        )


def cleanup_audio_submission(submission) -> None:
    _delete_file_field(submission.audio_file)
    _delete_file_field(submission.source_text_file)


def cleanup_handwritten_submission(submission) -> None:
    _delete_file_field(submission.image_file)
    _delete_file_field(submission.source_text_file)
    for image in submission.images.all():
        _delete_file_field(image.image_file)


def cleanup_ocr_submission(submission) -> None:
    # Stop an in-flight pipeline before its working files vanish underneath it.
    if (
        submission.status == OCRSubmissionStatus.PROCESSING
        and submission.celery_task_id
    ):
        try:
            current_app.control.revoke(submission.celery_task_id, terminate=True)
        except Exception:
            logger.warning(
                "Failed to revoke OCR task %s during delete",
                submission.celery_task_id,
                exc_info=True,
            )
    _delete_file_field(submission.preview_pdf)
    sub_dir = Path(settings.MEDIA_ROOT) / "ocr_submissions" / str(submission.id)
    if sub_dir.exists():
        shutil.rmtree(sub_dir, ignore_errors=True)


def cleanup_raw_text_donation(donation) -> None:
    for f in donation.files.all():
        _delete_file_field(f.file)


def cleanup_scanned_text_check(check) -> None:
    # Release the leased pages back to the shared document so other users can
    # claim them. Only ACTIVE claims hold a lease; terminal claims already
    # released. Must run inside the caller's transaction (select_for_update).
    if check.status != ScannedTextCheckStatus.ACTIVE:
        return
    document = ScannedTextDocument.objects.select_for_update().get(
        pk=check.document_id
    )
    released = set(check.claimed_page_indices or [])
    document.claimed_page_indices = [
        idx for idx in document.claimed_page_indices if idx not in released
    ]
    document.save(update_fields=["claimed_page_indices", "updated_at"])
