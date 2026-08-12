"""Public donation API — AI crawlers + the browser extension.

Four endpoints (text / image / video / audio) write one `PublicDonation` table,
accepting these identity modes on a single permission class:

  1. `X-Donation-Api-Key`  → a DB-issued agent key (PublicApiKey). All four
                             endpoints. No points.
  2. `Authorization: Bearer` → a signed-in user (the browser extension). TEXT
                             only (`allow_user_bearer`). Earns points.
  3. anonymous            → allowed if PUBLIC_DONATION_ALLOW_ANONYMOUS, which is
                             off: every donation is attributable to a key or an
                             account.

Auto-accept moderation: dedup (content_hash) + a Macedonian language gate for
text decide the status synchronously; media auto-accepts (its language can't be
verified from bytes here). Only signed-in owners earn points, capped per day.

Config: settings "Public donation API" section. Reuses the OCR-service shared-key
shape (views_ocr_service.HasOcrServiceKey), the raw-text dedup hash
(upload_limits.file_content_sha256), the IP hash (throttles.hash_client_ip), and
the points engine (leaderboard_points.sync_public_donation_points).
"""

import hashlib
import logging
import unicodedata
from urllib.parse import urlparse

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

import audit

from .choices import PublicContentType, PublicDonationStatus
from .language_detect import is_macedonian
from .leaderboard_points import sync_public_donation_points
from .models import PublicApiKey, PublicDonation
from .reviews import get_client_ip
from .throttles import (
    PublicDonationAnonThrottle,
    PublicDonationKeyThrottle,
    PublicDonationUserThrottle,
    hash_client_ip,
)
from .upload_limits import file_content_sha256, validate_total_upload_size

logger = logging.getLogger(__name__)

API_KEY_HEADER = "X-Donation-Api-Key"


# --- auth / identity ---------------------------------------------------------
def resolve_api_key(raw_key: str):
    """Return the active PublicApiKey for a raw key, or None. Lookup is by
    SHA-256 of the key (the raw key is never stored)."""
    if not raw_key:
        return None
    return PublicApiKey.objects.filter(
        key_hash=PublicApiKey.hash_key(raw_key), is_active=True
    ).first()


class PublicDonationPermission(BasePermission):
    """Allow a valid crawler key, OR (where the view permits it) a signed-in user,
    OR (optionally) anonymous. Stamps `request.donation_api_key` +
    `request.donation_requester_ident` for the key mode (read by the per-key
    throttle).

    The Bearer mode is per-view rather than global: the browser extension donates
    TEXT as the signed-in user and earns points for it, but media auto-accepts with
    no language or quality gate — only URL dedup — so a Bearer path there would be
    points for a pasted URL. Media is therefore key-only (and keyed donations score
    0 by design). See `allow_user_bearer` on each view.
    """

    message = (
        "Provide a valid X-Donation-Api-Key, or sign in to donate text."
    )

    def has_permission(self, request, view):
        supplied = request.headers.get(API_KEY_HEADER, "")
        if supplied:
            key_row = resolve_api_key(supplied)
            if key_row is None:
                return False  # a key was sent but is invalid → reject (no downgrade)
            request.donation_api_key = key_row
            request.donation_requester_ident = str(key_row.id)
            return True
        if request.user and request.user.is_authenticated:
            return bool(getattr(view, "allow_user_bearer", False))
        return bool(settings.PUBLIC_DONATION_ALLOW_ANONYMOUS)


# --- helpers -----------------------------------------------------------------
def _normalize_text(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def _page_text_of(item) -> str:
    """The donated page as one string, from whichever carrier the payload uses.

    `text` was originally required. From the browser extension's
    `schema_version: 2` the page arrives split into individually identified prose
    blocks in `texts` ({"t1": …, "t2": …}, emitted in document order) and `text`
    is omitted, because it was a verbatim join of the same blocks and roughly
    doubled every request body.

    Joining the values in payload order reproduces byte-for-byte what `text` used
    to contain, so `content_hash` stays comparable with pages donated under the
    old shape and dedup keeps working across the change. Payload order is what
    the client's own reference implementation uses (`Object.values(...).join(" ")`)
    and is document order; note that sorting the keys as strings would NOT be
    equivalent - it puts `t10` between `t1` and `t2`. A payload carrying neither
    field yields "" and falls through to the existing `text_too_short`.
    """
    text = item.get("text") or item.get("text_content") or ""
    if text:
        return text
    texts = item.get("texts")
    if isinstance(texts, dict):
        return " ".join(str(value) for value in texts.values())
    return ""


def _text_content_hash(normalized_text: str) -> str:
    return hashlib.sha256(normalized_text.encode("utf-8")).hexdigest()


def _url_content_hash(url: str) -> str:
    return hashlib.sha256((url or "").strip().encode("utf-8")).hexdigest()


def _domain_of(url: str) -> str:
    try:
        return (urlparse(url).hostname or "")[:255]
    except ValueError:
        return ""


def _parse_dt(value):
    if not value:
        return None
    try:
        return parse_datetime(str(value))
    except (ValueError, TypeError):
        return None


def _image_dims(upload):
    try:
        from PIL import Image

        upload.seek(0)
        with Image.open(upload) as im:
            return im.width, im.height
    except Exception:  # not an image / Pillow can't parse → leave null
        return None, None
    finally:
        try:
            upload.seek(0)
        except (OSError, ValueError):
            pass


def _result(donation=None, *, deduped=False, rejected_reason=None, content_type=None):
    if donation is not None:
        return {
            "id": str(donation.id),
            "status": donation.status,
            "contentType": donation.content_type,
            "deduped": deduped,
            "awardedPoints": donation.awarded_points,
            "rejectionReason": donation.rejection_reason or None,
        }
    return {
        "id": None,
        "status": PublicDonationStatus.REJECTED,
        "contentType": content_type,
        "deduped": deduped,
        "awardedPoints": 0,
        "rejectionReason": rejected_reason,
    }


def _summarize(results):
    return {
        "total": len(results),
        "accepted": sum(
            1
            for r in results
            if r["status"] == PublicDonationStatus.ACCEPTED and not r["deduped"]
        ),
        "rejected": sum(
            1 for r in results if r["status"] == PublicDonationStatus.REJECTED
        ),
        "duplicates": sum(1 for r in results if r["deduped"]),
    }


def _existing_active(content_hash: str):
    return (
        PublicDonation.objects.filter(content_hash=content_hash)
        .exclude(status=PublicDonationStatus.REJECTED)
        .first()
    )


# --- views -------------------------------------------------------------------
class _PublicDonationBaseView(APIView):
    content_type_value = None  # set by each concrete view
    # Media defaults to key-only: it auto-accepts on URL dedup alone, so a
    # points-earning Bearer path would pay for a pasted URL. Text opts in.
    allow_user_bearer = False
    permission_classes = [PublicDonationPermission]
    throttle_classes = [
        PublicDonationKeyThrottle,
        PublicDonationUserThrottle,
        PublicDonationAnonThrottle,
    ]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def post(self, request):
        items, err = self._extract_items(request)
        if err is not None:
            return err
        results = [self._process_item(request, item) for item in items]

        key = getattr(request, "donation_api_key", None)
        if key is not None:
            PublicApiKey.objects.filter(pk=key.pk).update(last_used_at=timezone.now())

        summary = _summarize(results)
        code = (
            status.HTTP_201_CREATED
            if summary["accepted"]
            else status.HTTP_200_OK
        )
        return Response({"results": results, **summary}, status=code)

    def _extract_items(self, request):
        # multipart (optional bytes) → exactly one item: form fields + the file
        if request.content_type and "multipart" in request.content_type:
            item = {k: request.data.get(k) for k in request.data.keys()}
            upload = request.FILES.get("file")
            if upload is not None:
                item["_upload"] = upload
            return [item], None

        data = request.data
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict) and isinstance(data.get("items"), list):
            items = data["items"]
        elif isinstance(data, dict):
            items = [data]
        else:
            return None, Response(
                {"error": "Invalid payload."}, status=status.HTTP_400_BAD_REQUEST
            )

        if not items:
            return None, Response(
                {"error": "No items provided."}, status=status.HTTP_400_BAD_REQUEST
            )
        max_batch = settings.PUBLIC_DONATION_MAX_BATCH
        if len(items) > max_batch:
            return None, Response(
                {"error": f"Batch too large (max {max_batch})."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return items, None

    def _process_item(self, request, item):
        if not isinstance(item, dict):
            return _result(
                rejected_reason="invalid_item",
                content_type=self.content_type_value,
            )
        if self.content_type_value == PublicContentType.TEXT:
            return self._process_text(request, item)
        return self._process_media(request, item)

    # -- attribution / provenance shared by text + media --
    def _provenance(self, item):
        source_url = (item.get("source_url") or "").strip()
        return {
            "source_url": source_url,
            "source_domain": _domain_of(source_url),
            "page_title": (item.get("page_title") or "")[:512],
            "page_language_asserted": (item.get("page_language") or "")[:16],
            "license": (item.get("license") or "")[:255],
            "retrieved_at": _parse_dt(item.get("retrieved_at")),
        }

    def _attribution(self, request):
        owner = request.user if request.user.is_authenticated else None
        api_key = getattr(request, "donation_api_key", None)
        ip = get_client_ip(request)
        return {
            "owner": owner,
            "api_key": api_key,
            "requester_label": (api_key.label if api_key else ""),
            "owner_ip_hash": (hash_client_ip(ip) if (owner is None and ip) else None),
            "user_agent": (request.headers.get("User-Agent") or "")[:512],
        }

    def _finalize(self, request, donation):
        """Save (race-safe against the dedup unique index), award points for a
        signed-in owner, audit, and build the result."""
        try:
            with transaction.atomic():
                donation.save()
        except IntegrityError:
            existing = _existing_active(donation.content_hash)
            if existing is not None:
                return _result(existing, deduped=True)
            return _result(
                rejected_reason="conflict", content_type=donation.content_type
            )

        if (
            donation.owner_id is not None
            and donation.status == PublicDonationStatus.ACCEPTED
        ):
            sync_public_donation_points(donation)  # mutates donation.awarded_points

        audit.log(
            "public_donation.created",
            request=request,
            target=donation,
            metadata={
                "content_type": donation.content_type,
                "status": donation.status,
                "source_domain": donation.source_domain,
                "requester": donation.requester_label,
                "awarded_points": donation.awarded_points,
            },
        )
        return _result(donation)

    # -- text --
    def _process_text(self, request, item):
        prov = self._provenance(item)
        if not prov["source_url"]:
            return _result(rejected_reason="missing_source_url", content_type="text")
        text = _page_text_of(item)
        normalized = _normalize_text(text)
        if len(normalized) < settings.PUBLIC_DONATION_MIN_TEXT_CHARS:
            return _result(rejected_reason="text_too_short", content_type="text")
        if len(normalized) > settings.PUBLIC_DONATION_MAX_TEXT_CHARS:
            return _result(rejected_reason="text_too_long", content_type="text")

        content_hash = _text_content_hash(normalized)
        existing = _existing_active(content_hash)
        if existing is not None:
            return _result(existing, deduped=True)

        passed, lang, conf = is_macedonian(
            normalized, settings.PUBLIC_DONATION_MIN_LANG_CONFIDENCE
        )
        if not passed:
            # Not persisted — keeps the corpus table free of non-Macedonian junk.
            return _result(rejected_reason="not_macedonian", content_type="text")

        donation = PublicDonation(
            content_type=PublicContentType.TEXT,
            status=PublicDonationStatus.ACCEPTED,
            content_hash=content_hash,
            text_content=text,
            character_length=len(text),
            word_count=len(normalized.split()),
            detected_language=lang,
            language_confidence=conf,
            language_checked_at=timezone.now(),
            **prov,
            **self._attribution(request),
        )
        return self._finalize(request, donation)

    # -- media (image / video / audio) --
    def _process_media(self, request, item):
        prov = self._provenance(item)
        media_url = (item.get("media_url") or item.get("asset_url") or "").strip()
        if not prov["source_url"] and not media_url:
            return _result(
                rejected_reason="missing_source_url",
                content_type=self.content_type_value,
            )

        upload = item.get("_upload")
        caption = (
            item.get("caption") or item.get("alt") or item.get("transcript") or ""
        )

        if upload is not None:
            try:
                validate_total_upload_size(
                    [upload],
                    settings.PUBLIC_DONATION_MAX_UPLOAD_BYTES,
                    "Media",
                )
            except DRFValidationError:
                return _result(
                    rejected_reason="file_too_large",
                    content_type=self.content_type_value,
                )
            content_hash = file_content_sha256(upload)
        else:
            content_hash = _url_content_hash(media_url or prov["source_url"])

        existing = _existing_active(content_hash)
        if existing is not None:
            return _result(existing, deduped=True)

        # Media auto-accepts; if a caption/transcript is present we record its
        # detected language (advisory), but absence of text doesn't reject media.
        detected_language, language_confidence, checked_at = "", None, None
        if caption.strip():
            _, detected_language, language_confidence = is_macedonian(
                _normalize_text(caption), settings.PUBLIC_DONATION_MIN_LANG_CONFIDENCE
            )
            checked_at = timezone.now()

        donation = PublicDonation(
            content_type=self.content_type_value,
            status=PublicDonationStatus.ACCEPTED,
            content_hash=content_hash,
            media_url=media_url,
            caption=(caption or None),
            detected_language=detected_language,
            language_confidence=language_confidence,
            language_checked_at=checked_at,
            **prov,
            **self._attribution(request),
        )
        if upload is not None:
            donation.file = upload
            donation.mime_type = (getattr(upload, "content_type", "") or "")[:128]
            donation.size_bytes = getattr(upload, "size", None)
            if self.content_type_value == PublicContentType.IMAGE:
                donation.width, donation.height = _image_dims(upload)
        return self._finalize(request, donation)


class PublicTextDonationView(_PublicDonationBaseView):
    content_type_value = PublicContentType.TEXT
    # The browser extension donates here as the signed-in user and earns points;
    # students' AI agents reach the same endpoint with an API key.
    allow_user_bearer = True


class PublicImageDonationView(_PublicDonationBaseView):
    content_type_value = PublicContentType.IMAGE


class PublicVideoDonationView(_PublicDonationBaseView):
    content_type_value = PublicContentType.VIDEO


class PublicAudioDonationView(_PublicDonationBaseView):
    content_type_value = PublicContentType.AUDIO


class PublicDonationDetailView(APIView):
    """Owner/key-scoped read-back: a key sees only its own donations; a signed-in
    user sees only theirs; anonymous callers get 404."""

    # Reading back your own donations is not donating — a signed-in user must keep
    # this even though the media *write* endpoints are key-only.
    allow_user_bearer = True
    permission_classes = [PublicDonationPermission]
    throttle_classes = [
        PublicDonationKeyThrottle,
        PublicDonationUserThrottle,
        PublicDonationAnonThrottle,
    ]

    def get(self, request, donation_id):
        key = getattr(request, "donation_api_key", None)
        if key is not None:
            qs = PublicDonation.objects.filter(api_key=key)
        elif request.user.is_authenticated:
            qs = PublicDonation.objects.filter(owner=request.user)
        else:
            return Response({"error": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        donation = qs.filter(id=donation_id).first()
        if donation is None:
            return Response({"error": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(_result(donation))
