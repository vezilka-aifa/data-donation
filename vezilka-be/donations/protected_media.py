"""Authenticated serving of user-uploaded media (#101).

All of ``MEDIA_ROOT`` is user-uploaded content (OCR scans, audio, handwriting
images, source-text files). nginx no longer serves ``/media/`` publicly; it
exposes the tree only through an ``internal;`` location at
``settings.X_ACCEL_MEDIA_PREFIX``. Reads must pass through a Django view that
authorises the caller and then emits an ``X-Accel-Redirect`` pointing into that
internal location, so nginx still streams the bytes (no gunicorn worker held
for the transfer).

In environments without nginx (BE-only dev compose, ``runserver``) set
``USE_X_ACCEL_REDIRECT=0`` and the helper streams the file directly instead.
"""

import mimetypes
from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import FileResponse, Http404, HttpResponse
from django.urls import reverse


def _media_relpath(abs_path: Path) -> str:
    """Path relative to MEDIA_ROOT; raises ValueError if it escapes the tree."""
    media_root = Path(settings.MEDIA_ROOT).resolve()
    return str(Path(abs_path).resolve().relative_to(media_root))


def serve_protected_media(
    abs_path, *, content_type=None, as_attachment=False, download_name=None
):
    """Serve a file under MEDIA_ROOT to an already-authorised caller.

    Behind nginx: returns an empty response carrying ``X-Accel-Redirect`` so
    nginx serves the file from its internal location. Without nginx: streams
    the bytes via ``FileResponse``. Callers MUST have performed their own
    ownership / staff check before invoking this.
    """
    abs_path = Path(abs_path)
    if not abs_path.is_file():
        raise Http404("File not found.")
    if content_type is None:
        content_type = (
            mimetypes.guess_type(abs_path.name)[0] or "application/octet-stream"
        )

    if getattr(settings, "USE_X_ACCEL_REDIRECT", False):
        try:
            rel = _media_relpath(abs_path)
        except ValueError:
            raise Http404("File not found.")
        response = HttpResponse(content_type=content_type)
        # nginx URL-decodes the X-Accel-Redirect target; quote everything but
        # the path separators so a stray space/# in a name can't truncate it.
        response["X-Accel-Redirect"] = settings.X_ACCEL_MEDIA_PREFIX + quote(rel)
        if as_attachment:
            response["Content-Disposition"] = (
                f'attachment; filename="{download_name or abs_path.name}"'
            )
        return response

    # Dev / no-nginx fallback.
    return FileResponse(
        open(abs_path, "rb"),
        content_type=content_type,
        as_attachment=as_attachment,
        filename=download_name,
    )


def admin_media_url(name: str) -> str:
    """Staff-gated URL for a FieldFile ``name`` - replaces ``FieldFile.url``
    in the admin now that ``/media/`` is no longer public."""
    return reverse("admin-media", args=[name])


@staff_member_required
def admin_media(request, path):
    """Staff-only serve for the Django admin inline previews (#101/#202)."""
    base = Path(settings.MEDIA_ROOT).resolve()
    target = (base / path).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        raise Http404("File not found.")
    return serve_protected_media(target)
