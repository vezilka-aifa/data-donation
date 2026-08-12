import hashlib

from django.conf import settings
from rest_framework.throttling import BaseThrottle, SimpleRateThrottle


def actor_ident(throttle: SimpleRateThrottle, request) -> str:
    if request.user.is_authenticated:
        return f"user:{request.user.pk}"
    return f"ip:{throttle.get_ident(request)}"


def hash_client_ip(client_ip: str) -> str:
    """SHA-256 hex of a client IP. Used everywhere we need to identify
    anonymous actors without persisting raw IPs (GDPR). Stable across
    process restarts; no salt - the raw IP would be guessable from the
    hash either way, the point is to avoid storing it."""
    return hashlib.sha256(client_ip.encode("utf-8")).hexdigest()


class ActorRateThrottle(SimpleRateThrottle):
    rate_setting_name = None

    def get_rate(self):
        return getattr(settings, self.rate_setting_name)

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": actor_ident(self, request),
        }


# Text reservation + audio/handwriting upload are split into anon vs auth tiers
# (same shape as OCR / raw-text below): authenticated donors get a high cap so a
# genuine power-donor isn't throttled, while anonymous donors stay tightly
# capped against scripted abuse on these heavy/file endpoints. Each class
# short-circuits (returns None cache key) for the actor type it doesn't cover.


class TextReservationAnonymousThrottle(SimpleRateThrottle):
    scope = "text_reservation_anon"

    def get_rate(self):
        return settings.TEXT_RESERVATION_ANON_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class TextReservationAuthenticatedThrottle(SimpleRateThrottle):
    scope = "text_reservation_auth"

    def get_rate(self):
        return settings.TEXT_RESERVATION_AUTH_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if not request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": request.user.pk,
        }


class HandwritingUploadAnonymousThrottle(SimpleRateThrottle):
    scope = "handwriting_upload_anon"

    def get_rate(self):
        return settings.HANDWRITING_UPLOAD_ANON_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class HandwritingUploadAuthenticatedThrottle(SimpleRateThrottle):
    scope = "handwriting_upload_auth"

    def get_rate(self):
        return settings.HANDWRITING_UPLOAD_AUTH_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if not request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": request.user.pk,
        }


class AudioUploadAnonymousThrottle(SimpleRateThrottle):
    scope = "audio_upload_anon"

    def get_rate(self):
        return settings.AUDIO_UPLOAD_ANON_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class AudioUploadAuthenticatedThrottle(SimpleRateThrottle):
    scope = "audio_upload_auth"

    def get_rate(self):
        return settings.AUDIO_UPLOAD_AUTH_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if not request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": request.user.pk,
        }


class OCRAnonymousUploadThrottle(SimpleRateThrottle):
    scope = "ocr_anon_upload"

    def get_rate(self):
        return settings.OCR_ANON_UPLOAD_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class OCRAuthenticatedUploadThrottle(SimpleRateThrottle):
    scope = "ocr_auth_upload"

    def get_rate(self):
        return settings.OCR_AUTH_UPLOAD_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if not request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": request.user.pk,
        }


class OCRJobThrottle(SimpleRateThrottle):
    rate_setting_name = None

    def get_rate(self):
        return getattr(settings, self.rate_setting_name)

    def get_cache_key(self, request, view):
        job_id = view.kwargs.get("job_id", "unknown")
        return self.cache_format % {
            "scope": self.scope,
            "ident": f"{job_id}:{actor_ident(self, request)}",
        }


class OCRStatusThrottle(OCRJobThrottle):
    scope = "ocr_status"
    rate_setting_name = "OCR_STATUS_THROTTLE_RATE"


class OCRUpdateThrottle(OCRJobThrottle):
    scope = "ocr_update"
    rate_setting_name = "OCR_UPDATE_THROTTLE_RATE"


class OCRSubmitThrottle(ActorRateThrottle):
    scope = "ocr_submit"
    rate_setting_name = "OCR_SUBMIT_THROTTLE_RATE"


class OcrServiceKeyThrottle(SimpleRateThrottle):
    """Rate-limit the OCR service by the validated shared-key digest."""

    rate_setting_name = None

    def get_rate(self):
        return getattr(settings, self.rate_setting_name)

    def get_cache_key(self, request, view):
        key_digest = getattr(request, "ocr_requester_label", "")
        if not key_digest:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": key_digest,
        }


class OcrServiceUploadThrottle(OcrServiceKeyThrottle):
    scope = "ocr_service_upload"
    rate_setting_name = "OCR_SERVICE_UPLOAD_THROTTLE_RATE"


class OcrServiceStatusThrottle(OcrServiceKeyThrottle):
    scope = "ocr_service_status"
    rate_setting_name = "OCR_SERVICE_STATUS_THROTTLE_RATE"


class RawTextDonationAnonymousThrottle(SimpleRateThrottle):
    scope = "raw_text_donation_anon"

    def get_rate(self):
        return settings.RAW_TEXT_DONATION_ANON_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class RawTextDonationAuthenticatedThrottle(SimpleRateThrottle):
    scope = "raw_text_donation_auth"

    def get_rate(self):
        return settings.RAW_TEXT_DONATION_AUTH_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if not request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": request.user.pk,
        }


class ScannedTextClaimAnonymousThrottle(SimpleRateThrottle):
    scope = "scanned_text_claim_anon"

    def get_rate(self):
        return settings.SCANNED_TEXT_CLAIM_ANON_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class ScannedTextClaimAuthenticatedThrottle(SimpleRateThrottle):
    scope = "scanned_text_claim_auth"

    def get_rate(self):
        return settings.SCANNED_TEXT_CLAIM_AUTH_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if not request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": request.user.pk,
        }


class ScannedTextClaimScopedThrottle(SimpleRateThrottle):
    """Per-claim throttle base - keyed by (claim_id, actor) so the user
    can't hammer one claim endpoint but is free to work on multiple
    claims at once."""

    rate_setting_name = None

    def get_rate(self):
        return getattr(settings, self.rate_setting_name)

    def get_cache_key(self, request, view):
        claim_id = view.kwargs.get("claim_id", "unknown")
        return self.cache_format % {
            "scope": self.scope,
            "ident": f"{claim_id}:{actor_ident(self, request)}",
        }


class ScannedTextUpdateThrottle(ScannedTextClaimScopedThrottle):
    scope = "scanned_text_update"
    rate_setting_name = "SCANNED_TEXT_UPDATE_THROTTLE_RATE"


class ScannedTextSubmitThrottle(ActorRateThrottle):
    scope = "scanned_text_submit"
    rate_setting_name = "SCANNED_TEXT_SUBMIT_THROTTLE_RATE"


class ReviewSubmitThrottle(ActorRateThrottle):
    scope = "review_submit"
    rate_setting_name = "REVIEW_SUBMIT_THROTTLE_RATE"


class OCRConcurrentSubmissionThrottle(BaseThrottle):
    """Caps the number of in-flight (PROCESSING) OCR submissions an
    actor can have at once. Sits alongside the rate throttles, not
    instead of them - the rate throttle caps submissions/hour; this
    one caps concurrent submissions.

    Without this, one anonymous IP can open multiple long-running OCR
    jobs in quick succession and pin a chunk of the worker pool for
    the full duration, starving everyone else under the 5/hour rate
    limit. Auth users get a higher cap because their failure path is
    recoverable (notification email).

    DB query is indexed (owner / owner_ip_hash + status).
    """

    def allow_request(self, request, view):
        from .choices import OCRSubmissionStatus
        from .models import OCRSubmission

        if request.user.is_authenticated:
            limit = int(settings.OCR_MAX_CONCURRENT_PER_USER_AUTH)
            in_flight = OCRSubmission.objects.filter(
                status=OCRSubmissionStatus.PROCESSING,
                owner=request.user,
            ).count()
        else:
            limit = int(settings.OCR_MAX_CONCURRENT_PER_IP_ANON)
            client_ip = self.get_ident(request)
            in_flight = OCRSubmission.objects.filter(
                status=OCRSubmissionStatus.PROCESSING,
                owner_ip_hash=hash_client_ip(client_ip),
            ).count()

        return in_flight < limit

    def wait(self):
        # No meaningful Retry-After for a concurrency cap - the client
        # should poll their existing jobs and retry once one completes.
        return None


# Public donation API (AI crawlers + browser extension). The endpoint accepts
# three identity modes (validated API key / authenticated user / anonymous); one
# throttle per mode, each returning None (short-circuit) for the modes it doesn't
# cover, so exactly one bucket applies per request. `request.donation_requester_ident`
# is stamped by donations.views_public.PublicDonationPermission for the key mode.


class PublicDonationKeyThrottle(SimpleRateThrottle):
    """Per-API-key bucket for crawler traffic (high cap, trusted callers)."""

    scope = "public_donation_key"

    def get_rate(self):
        return settings.PUBLIC_DONATION_KEY_THROTTLE_RATE

    def get_cache_key(self, request, view):
        ident = getattr(request, "donation_requester_ident", "")
        if not ident:
            return None
        return self.cache_format % {"scope": self.scope, "ident": ident}


class PublicDonationUserThrottle(SimpleRateThrottle):
    """Per-user bucket for signed-in (extension) donors."""

    scope = "public_donation_user"

    def get_rate(self):
        return settings.PUBLIC_DONATION_USER_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if getattr(request, "donation_requester_ident", ""):
            return None  # API-key request → handled by the key throttle
        if not request.user.is_authenticated:
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class PublicDonationAnonThrottle(SimpleRateThrottle):
    """Per-IP bucket for anonymous (unauthenticated, keyless) donors."""

    scope = "public_donation_anon"

    def get_rate(self):
        return settings.PUBLIC_DONATION_ANON_THROTTLE_RATE

    def get_cache_key(self, request, view):
        if getattr(request, "donation_requester_ident", ""):
            return None
        if request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }

