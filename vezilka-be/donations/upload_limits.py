import hashlib
import io
import logging
import math
import os
import zipfile
from xml.etree import ElementTree as ET

from django.conf import settings
from rest_framework import serializers


logger = logging.getLogger(__name__)


# Source-text uploads (the optional PDF/PNG/JPG donors attach in
# self-text mode). Hardcoded here for now; promote to settings if we
# ever need per-env tuning.
SOURCE_TEXT_MAX_BYTES = 50 * 1024 * 1024
SOURCE_TEXT_MAX_PDF_PAGES = 50
SOURCE_TEXT_MAX_IMAGE_DIM = 10_000
SOURCE_TEXT_ALLOWED_EXTS = (".pdf", ".png", ".jpg", ".jpeg")


def uploaded_size(uploaded_file) -> int:
    return int(getattr(uploaded_file, "size", 0) or 0)


def total_uploaded_size(uploaded_files) -> int:
    return sum(uploaded_size(uploaded_file) for uploaded_file in uploaded_files)


def format_bytes(size: int) -> str:
    mb = size / (1024 * 1024)
    if mb >= 1:
        return f"{mb:.0f} MB"
    return f"{size} bytes"


def validate_total_upload_size(uploaded_files, max_size: int, label: str) -> None:
    total_size = total_uploaded_size(uploaded_files)
    if total_size > max_size:
        raise serializers.ValidationError(
            {
                "files": (
                    f"{label} uploads can be at most {format_bytes(max_size)} total."
                )
            }
        )


def validate_ocr_total_upload_size(uploaded_files) -> None:
    validate_total_upload_size(
        uploaded_files,
        settings.OCR_MAX_TOTAL_UPLOAD_SIZE_BYTES,
        "OCR",
    )


def validate_handwriting_upload_limits(uploaded_files) -> None:
    if len(uploaded_files) > settings.HANDWRITING_MAX_IMAGE_COUNT:
        raise serializers.ValidationError(
            {
                "image_files": (
                    "Handwriting submissions can include at most "
                    f"{settings.HANDWRITING_MAX_IMAGE_COUNT} images."
                )
            }
        )
    validate_total_upload_size(
        uploaded_files,
        settings.HANDWRITING_MAX_TOTAL_UPLOAD_SIZE_BYTES,
        "Handwriting",
    )


# Raw-text donation (drag-and-drop only - no OCR, no transcription).
# Broader format allowlist than OCR because the admin reviews these by
# hand; Word docs and TIFFs are stored as-is for the queue.
RAW_TEXT_ALLOWED_EXTS = (
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".tiff",
    ".tif",
    ".doc",
    ".docx",
)

# Word documents are still ACCEPTED as donations, but temporarily HIDDEN from
# community review: browsers can't render .doc/.docx inline, so reviewers would
# be forced to download them. Until an inline viewer lands, these are excluded
# from the review scheduler / submit / media paths (nothing is deleted).
RAW_TEXT_WORD_EXTS = (".doc", ".docx")


def raw_text_filename_is_word(name) -> bool:
    return (name or "").lower().endswith(RAW_TEXT_WORD_EXTS)


def exclude_word_documents(file_qs):
    """Drop Word docs (.doc/.docx) from a RawTextDonationFile queryset - they
    aren't reviewable inline yet. Matches on the original filename extension
    (validated at upload), which is more reliable than the client mime type."""
    from django.db.models import Q

    return file_qs.exclude(
        Q(original_filename__iendswith=".doc")
        | Q(original_filename__iendswith=".docx")
    )
RAW_TEXT_ALLOWED_MIMES = frozenset(
    {
        "application/pdf",
        "image/jpeg",
        "image/png",
        "image/tiff",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        # Some browsers send octet-stream for .doc/.docx - the extension
        # check below catches the imposters.
        "application/octet-stream",
    }
)


def validate_raw_text_files(uploaded_files) -> None:
    """Full gate for the drag-and-drop raw-text donation upload.

    - Caps the file count against ``RAW_TEXT_MAX_FILE_COUNT``.
    - Caps the total payload size against
      ``RAW_TEXT_MAX_TOTAL_UPLOAD_SIZE_BYTES``.
    - Validates each file's extension against the allowlist (server-side
      because the FE ``accept`` attribute is advisory only).
    """
    if not uploaded_files:
        raise serializers.ValidationError(
            {"files": "At least one file is required."}
        )

    max_count = settings.RAW_TEXT_MAX_FILE_COUNT
    if len(uploaded_files) > max_count:
        raise serializers.ValidationError(
            {
                "files": (
                    "Raw text donations can include at most "
                    f"{max_count} files per submission."
                )
            }
        )

    validate_total_upload_size(
        uploaded_files,
        settings.RAW_TEXT_MAX_TOTAL_UPLOAD_SIZE_BYTES,
        "Raw text donation",
    )

    for uploaded_file in uploaded_files:
        name = getattr(uploaded_file, "name", "") or ""
        ext = os.path.splitext(name)[1].lower()
        if ext not in RAW_TEXT_ALLOWED_EXTS:
            raise serializers.ValidationError(
                {
                    "files": (
                        f"Unsupported file type: {name!r}. Allowed: "
                        f"{', '.join(RAW_TEXT_ALLOWED_EXTS)}."
                    )
                }
            )


# Cheap heuristic for Word page estimation when no authoritative count is
# available: ~500 words per page (a loose A4 prose average). Only used as a
# fallback for .docx files missing a cached <Pages> value; raw-text points
# are admin-gated, so approximate is fine.
_WORDS_PER_PAGE_ESTIMATE = 500
# OOXML extended-properties namespace, where Word caches <Pages>.
_OOXML_EXT_PROPS_NS = (
    "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
)


def _seek_zero(uploaded_file) -> None:
    try:
        uploaded_file.seek(0)
    except (AttributeError, OSError):
        pass


def file_content_sha256(uploaded_file) -> str:
    """SHA-256 hex digest of an uploaded file's bytes, streamed in chunks so
    large uploads (raw-text allows up to 600 MB) don't load fully into RAM.
    Rewinds the stream before and after so the FileField can still persist
    the bytes afterwards.
    """
    _seek_zero(uploaded_file)
    h = hashlib.sha256()
    for chunk in uploaded_file.chunks():
        h.update(chunk)
    _seek_zero(uploaded_file)
    return h.hexdigest()


def _pdf_page_count(data: bytes) -> int:
    import fitz  # PyMuPDF

    with fitz.open(stream=data, filetype="pdf") as doc:
        return max(1, doc.page_count)


def _docx_page_count(data: bytes) -> int:
    """Cheap .docx page estimate - never renders.

    Prefers the ``<Pages>`` value Word caches in ``docProps/app.xml``. If
    that's absent (LibreOffice / python-docx / scripted files often omit
    it), falls back to a word-count estimate off ``word/document.xml``,
    then to 1.
    """
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = set(zf.namelist())
        if "docProps/app.xml" in names:
            try:
                root = ET.fromstring(zf.read("docProps/app.xml"))
                pages_el = root.find(f"{{{_OOXML_EXT_PROPS_NS}}}Pages")
                if pages_el is not None and pages_el.text:
                    pages = int(pages_el.text.strip())
                    if pages > 0:
                        return pages
            except (ET.ParseError, ValueError):
                pass
        if "word/document.xml" in names:
            try:
                text = ET.tostring(
                    ET.fromstring(zf.read("word/document.xml")),
                    encoding="unicode",
                    method="text",
                )
                words = len(text.split())
                if words > 0:
                    return max(1, math.ceil(words / _WORDS_PER_PAGE_ESTIMATE))
            except ET.ParseError:
                pass
    return 1


def compute_raw_text_file_page_count(uploaded_file) -> int:
    """Best-effort billable page count for a raw-text upload.

    Exact for PDFs (PyMuPDF metadata read - no rendering), a cheap
    estimate for ``.docx``, and 1 for everything else (images are billed
    flat per-image; ``.doc`` has no cheap page source). Any failure
    degrades to 1 so a malformed upload never blocks the donation. Always
    rewinds the stream before returning so the caller can still persist
    the file bytes.
    """
    name = getattr(uploaded_file, "name", "") or ""
    ext = os.path.splitext(name)[1].lower()
    if ext not in (".pdf", ".docx"):
        return 1
    try:
        _seek_zero(uploaded_file)
        data = uploaded_file.read()
        return _pdf_page_count(data) if ext == ".pdf" else _docx_page_count(data)
    except Exception:
        logger.warning(
            "Raw-text page-count probe failed for %r; defaulting to 1.",
            name,
            exc_info=True,
        )
        return 1
    finally:
        _seek_zero(uploaded_file)


def validate_audio_upload_size(uploaded_file) -> None:
    if uploaded_size(uploaded_file) > settings.AUDIO_MAX_UPLOAD_SIZE_BYTES:
        raise serializers.ValidationError(
            {
                "audio_file": (
                    "Audio uploads can be at most "
                    f"{format_bytes(settings.AUDIO_MAX_UPLOAD_SIZE_BYTES)}."
                )
            }
        )


# #88 - audio upload allowlist. The FE recorder ships either webm/opus
# (Chrome/Firefox/Edge MediaRecorder default) or mp4/aac (Safari). The
# other entries (.ogg, .mp3, .wav, .m4a) cover users who upload a file
# they recorded elsewhere. Anything outside this list is rejected:
# pre-#88, the AudioField accepted arbitrary binary because the
# per-field `validate_audio_file` only fires when `audio_file` is in
# validated_data - a JSON POST with no file or a missing field walked
# straight past size + content checks, and there was no MIME / extension
# check at all. End result: anyone could stash arbitrary blobs in
# `/media/audio_submissions/...` as a low-cost storage abuse vector.
AUDIO_ALLOWED_EXTS = (".webm", ".ogg", ".mp3", ".wav", ".m4a", ".mp4")
AUDIO_ALLOWED_MIMES = frozenset(
    {
        "audio/webm",
        "audio/ogg",
        "audio/mpeg",
        "audio/mp3",
        "audio/wav",
        "audio/x-wav",
        "audio/wave",
        "audio/mp4",
        "audio/x-m4a",
        "audio/aac",
        # Some browsers (Safari quirk) report MediaRecorder output as
        # video/mp4 even for audio-only tracks. Accept it; the file
        # extension still has to match an audio one.
        "video/mp4",
        "video/webm",
    }
)


def validate_audio_upload(uploaded_file) -> None:
    """Full audio upload gate. Called from AudioSubmissionSerializer.validate
    (NOT validate_audio_file) so a missing-file submission also lands here.
    Size + extension + MIME allowlist.
    """
    if uploaded_file is None:
        raise serializers.ValidationError(
            {"audio_file": "This field is required."}
        )
    validate_audio_upload_size(uploaded_file)

    name = getattr(uploaded_file, "name", "") or ""
    ext = os.path.splitext(name)[1].lower()
    if ext not in AUDIO_ALLOWED_EXTS:
        raise serializers.ValidationError(
            {
                "audio_file": (
                    "Audio file extension must be one of: "
                    f"{', '.join(AUDIO_ALLOWED_EXTS)}."
                )
            }
        )

    content_type = (getattr(uploaded_file, "content_type", "") or "").lower()
    # Strip any `;codecs=...` parameter - MediaRecorder ships these.
    base_mime = content_type.split(";", 1)[0].strip()
    if base_mime and base_mime not in AUDIO_ALLOWED_MIMES:
        raise serializers.ValidationError(
            {
                "audio_file": (
                    f"Audio MIME type {base_mime!r} is not allowed."
                )
            }
        )


def probe_source_text_file(uploaded_file) -> dict:
    """Probe an uploaded source-text file (PDF/PNG/JPG/JPEG).

    Returns ``{"is_digital": bool, "page_count": int | None}`` where
    ``is_digital`` is True iff PyMuPDF can extract a non-empty text
    layer (PDFs only - images are always non-digital). ``page_count``
    is None for images.

    Raises ``serializers.ValidationError`` for: size > 50 MB, unknown
    extension, PDF page count > 50, image dimensions > 10,000 px per
    side, or a corrupt / unreadable file.

    Caller must seek the file back to 0 if it wants to re-read the
    bytes - this helper rewinds before returning, but callers that
    pass an already-consumed stream get undefined behaviour.
    """
    if uploaded_file is None:
        return {"is_digital": None, "page_count": None}

    size = uploaded_size(uploaded_file)
    if size > SOURCE_TEXT_MAX_BYTES:
        raise serializers.ValidationError(
            {
                "source_text_file": (
                    "Source text file uploads can be at most "
                    f"{format_bytes(SOURCE_TEXT_MAX_BYTES)}."
                )
            }
        )

    name = getattr(uploaded_file, "name", "") or ""
    ext = os.path.splitext(name)[1].lower()
    if ext not in SOURCE_TEXT_ALLOWED_EXTS:
        raise serializers.ValidationError(
            {
                "source_text_file": (
                    "Source text file must be a PDF, PNG, JPG or JPEG."
                )
            }
        )

    try:
        uploaded_file.seek(0)
    except (AttributeError, OSError):
        pass

    if ext == ".pdf":
        try:
            import fitz  # PyMuPDF
        except ImportError as exc:
            raise serializers.ValidationError(
                {"source_text_file": "Server is missing PDF support."}
            ) from exc
        try:
            data = uploaded_file.read()
            with fitz.open(stream=data, filetype="pdf") as doc:
                page_count = doc.page_count
                if page_count > SOURCE_TEXT_MAX_PDF_PAGES:
                    raise serializers.ValidationError(
                        {
                            "source_text_file": (
                                "PDF can have at most "
                                f"{SOURCE_TEXT_MAX_PDF_PAGES} pages "
                                f"(got {page_count})."
                            )
                        }
                    )
                is_digital = any(
                    page.get_text("text").strip() for page in doc
                )
        except serializers.ValidationError:
            raise
        except Exception as exc:
            raise serializers.ValidationError(
                {"source_text_file": f"Could not parse PDF: {exc}"}
            ) from exc
        finally:
            try:
                uploaded_file.seek(0)
            except (AttributeError, OSError):
                pass
        return {"is_digital": is_digital, "page_count": page_count}

    # Image branch - PNG / JPG / JPEG
    try:
        from PIL import Image
    except ImportError as exc:
        raise serializers.ValidationError(
            {"source_text_file": "Server is missing image support."}
        ) from exc
    try:
        with Image.open(uploaded_file) as img:
            width, height = img.size
        if max(width, height) > SOURCE_TEXT_MAX_IMAGE_DIM:
            raise serializers.ValidationError(
                {
                    "source_text_file": (
                        f"Image dimensions ({width}x{height}) exceed the "
                        f"{SOURCE_TEXT_MAX_IMAGE_DIM} px per-side limit."
                    )
                }
            )
    except serializers.ValidationError:
        raise
    except Exception as exc:
        raise serializers.ValidationError(
            {"source_text_file": f"Could not parse image: {exc}"}
        ) from exc
    finally:
        try:
            uploaded_file.seek(0)
        except (AttributeError, OSError):
            pass

    return {"is_digital": False, "page_count": None}


# Profile avatars. JPG/PNG only; re-encoded server-side to a normalized
# square JPEG so the stored file is small, uniform, and EXIF-stripped
# (defends against EXIF GPS leakage + a class of malicious-image tricks).
# The FE already sends a cropped square, but we normalize defensively.
AVATAR_ALLOWED_EXTS = (".jpg", ".jpeg", ".png")
AVATAR_ALLOWED_MIMES = frozenset({"image/jpeg", "image/png"})


def validate_avatar_upload(uploaded_file) -> None:
    """Full gate for a profile-avatar upload: size, extension, MIME, and a
    Pillow integrity + per-side dimension probe. Raises
    ``serializers.ValidationError`` (field ``avatar``) on any failure.
    Rewinds the stream before returning so the caller can re-read it.
    """
    if uploaded_file is None:
        raise serializers.ValidationError({"avatar": "This field is required."})

    if uploaded_size(uploaded_file) > settings.AVATAR_MAX_UPLOAD_SIZE_BYTES:
        raise serializers.ValidationError(
            {
                "avatar": (
                    "Avatar uploads can be at most "
                    f"{format_bytes(settings.AVATAR_MAX_UPLOAD_SIZE_BYTES)}."
                )
            }
        )

    name = getattr(uploaded_file, "name", "") or ""
    ext = os.path.splitext(name)[1].lower()
    if ext not in AVATAR_ALLOWED_EXTS:
        raise serializers.ValidationError(
            {"avatar": "Avatar must be a JPG or PNG image."}
        )

    content_type = (getattr(uploaded_file, "content_type", "") or "").lower()
    base_mime = content_type.split(";", 1)[0].strip()
    if base_mime and base_mime not in AVATAR_ALLOWED_MIMES:
        raise serializers.ValidationError(
            {"avatar": f"Avatar MIME type {base_mime!r} is not allowed."}
        )

    try:
        from PIL import Image
    except ImportError as exc:
        raise serializers.ValidationError(
            {"avatar": "Server is missing image support."}
        ) from exc

    _seek_zero(uploaded_file)
    try:
        # verify() detects truncated/corrupt payloads but consumes the
        # image object, so reopen on a fresh stream to read dimensions.
        with Image.open(uploaded_file) as probe:
            probe.verify()
        _seek_zero(uploaded_file)
        with Image.open(uploaded_file) as img:
            width, height = img.size
        if max(width, height) > settings.AVATAR_MAX_INPUT_DIM:
            raise serializers.ValidationError(
                {
                    "avatar": (
                        f"Avatar dimensions ({width}x{height}) exceed the "
                        f"{settings.AVATAR_MAX_INPUT_DIM} px per-side limit."
                    )
                }
            )
    except serializers.ValidationError:
        raise
    except Exception as exc:
        raise serializers.ValidationError(
            {"avatar": f"Could not parse image: {exc}"}
        ) from exc
    finally:
        _seek_zero(uploaded_file)


def normalize_avatar_image(uploaded_file) -> bytes:
    """Return normalized avatar bytes: EXIF-oriented, alpha flattened onto
    white, centre-cropped to a square, resized to ``AVATAR_OUTPUT_SIZE_PX``,
    and saved as JPEG. Strips all metadata via the re-encode. Assumes the
    file already passed ``validate_avatar_upload``.
    """
    from PIL import Image, ImageOps

    _seek_zero(uploaded_file)
    with Image.open(uploaded_file) as img:
        # Honour EXIF orientation before we strip metadata, else phone
        # photos land rotated.
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            if img.mode in ("RGBA", "LA", "P"):
                rgba = img.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[-1])
                img = background
            else:
                img = img.convert("RGB")
        size = settings.AVATAR_OUTPUT_SIZE_PX
        # Centre-crop to square, then downscale to the target box.
        img = ImageOps.fit(img, (size, size), method=Image.LANCZOS)
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=85, optimize=True)
    _seek_zero(uploaded_file)
    return buffer.getvalue()


def reconcile_is_digital(donor_value, server_value, *, submission_kind: str):
    """Hybrid contract: donor asserts, server verifies. If the two
    disagree, the server wins. Log so we get a feedback signal on
    donor accuracy over time.

    Returns ``(final_value, override_info)`` where ``override_info`` is a
    dict ``{"donor": ..., "server": ...}`` when the donor's value was
    overridden, else ``None``. Callers (views) use ``override_info`` to
    emit a `donation.is_digital_corrected` audit event with request
    context.
    """
    if server_value is None:
        return donor_value, None
    if donor_value is not None and bool(donor_value) != bool(server_value):
        logger.warning(
            "%s submission: donor-asserted is_digital=%s overridden by "
            "server probe to %s",
            submission_kind,
            donor_value,
            server_value,
        )
        return server_value, {
            "donor": bool(donor_value),
            "server": bool(server_value),
        }
    return server_value, None
