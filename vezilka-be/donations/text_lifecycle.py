import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .choices import (
    ALL_MODALITIES,
    DonationModality,
    SubmissionStatus,
    TextAvailabilityStatus,
)
from .models import AvailableText


class TextLifecycleError(Exception):
    status_code = 409


class NoAvailableTextError(TextLifecycleError):
    status_code = 404

    def __init__(self, message="No available texts at the moment."):
        super().__init__(message)


class InvalidTextLifecycleInputError(TextLifecycleError):
    status_code = 400


class TextReservationError(TextLifecycleError):
    status_code = 409


def reservation_ttl_hours() -> int:
    return max(1, int(getattr(settings, "TEXT_RESERVATION_TTL_HOURS", 24)))


def reservation_ttl_seconds() -> int:
    return reservation_ttl_hours() * 60 * 60


def reservation_cutoff(now=None):
    now = now or timezone.now()
    return now - timedelta(hours=reservation_ttl_hours())


def is_reservation_expired(text: AvailableText, now=None) -> bool:
    if text.status != TextAvailabilityStatus.RESERVED:
        return False
    if text.reserved_at is None:
        return True
    now = now or timezone.now()
    return text.reserved_at <= reservation_cutoff(now=now)


def _normalize_token(token: str | None) -> str | None:
    if token is None:
        return None
    cleaned = str(token).strip()
    return cleaned or None


def _normalize_modality(modality: str | None) -> str | None:
    if modality is None:
        return None
    cleaned = str(modality).strip().lower()
    if cleaned == "":
        return None
    if cleaned not in ALL_MODALITIES:
        raise InvalidTextLifecycleInputError(
            f"Unsupported modality '{modality}'. "
            f"Expected one of: {sorted(ALL_MODALITIES)}."
        )
    return cleaned


def _is_owner_or_token_match(
    text: AvailableText,
    *,
    user,
    reservation_token: str | None,
) -> bool:
    if user and user.is_authenticated and text.reserved_by_id == user.id:
        return True
    return (
        reservation_token is not None
        and text.reserved_by_id is None
        and text.reservation_token == reservation_token
    )


def _set_available(text: AvailableText) -> None:
    if (
        text.status == TextAvailabilityStatus.AVAILABLE
        and text.reserved_by_id is None
        and text.reserved_at is None
        and not text.reservation_token
        and text.reservation_modality is None
    ):
        return
    text.status = TextAvailabilityStatus.AVAILABLE
    text.reserved_by = None
    text.reserved_at = None
    text.reservation_token = None
    text.reservation_modality = None
    text.save(
        update_fields=[
            "status",
            "reserved_by",
            "reserved_at",
            "reservation_token",
            "reservation_modality",
            "updated_at",
        ]
    )


def _set_locked(text: AvailableText) -> None:
    if text.status == TextAvailabilityStatus.LOCKED:
        return
    text.status = TextAvailabilityStatus.LOCKED
    text.save(update_fields=["status", "updated_at"])


def _mark_donated_and_retire(text: AvailableText, modality: str) -> None:
    """Record a successful donation for `modality` and return the text to the
    appropriate pool state.

    - Appends `modality` to `donated_modalities` (idempotent).
    - Clears all reservation fields.
    - If every modality has now been donated, sets status to CONSUMED.
      Otherwise sets status back to AVAILABLE so the text can be picked up
      again for the remaining modalities.
    """
    donated = set(text.donated_modalities or [])
    donated.add(modality)
    text.donated_modalities = sorted(donated)
    text.reserved_by = None
    text.reserved_at = None
    text.reservation_token = None
    text.reservation_modality = None
    if donated >= ALL_MODALITIES:
        text.status = TextAvailabilityStatus.CONSUMED
    else:
        text.status = TextAvailabilityStatus.AVAILABLE
    text.save(
        update_fields=[
            "status",
            "donated_modalities",
            "reserved_by",
            "reserved_at",
            "reservation_token",
            "reservation_modality",
            "updated_at",
        ]
    )


def release_stale_text_reservations(*, now=None) -> int:
    now = now or timezone.now()
    cutoff = reservation_cutoff(now=now)
    return (
        AvailableText.objects.filter(status=TextAvailabilityStatus.RESERVED)
        .filter(Q(reserved_at__isnull=True) | Q(reserved_at__lte=cutoff))
        .update(
            status=TextAvailabilityStatus.AVAILABLE,
            reserved_by=None,
            reserved_at=None,
            reservation_token=None,
            reservation_modality=None,
        )
    )


def reserve_next_text_for_actor(
    *,
    user,
    reservation_token: str | None = None,
    replace_text_id: str | None = None,
    modality: str | None = None,
):
    now = timezone.now()
    release_stale_text_reservations(now=now)

    token = _normalize_token(reservation_token)
    if (not user or not user.is_authenticated) and token is None:
        token = uuid.uuid4().hex

    modality_value = _normalize_modality(modality)

    replace_uuid = None
    if replace_text_id:
        try:
            replace_uuid = uuid.UUID(str(replace_text_id))
        except (TypeError, ValueError):
            raise InvalidTextLifecycleInputError("Invalid replace_text_id.")

    with transaction.atomic():
        previous_text = None
        release_previous = False

        if replace_uuid:
            try:
                previous_text = AvailableText.objects.select_for_update().get(
                    pk=replace_uuid
                )
            except AvailableText.DoesNotExist:
                previous_text = None

            if (
                previous_text
                and previous_text.status == TextAvailabilityStatus.RESERVED
            ):
                if is_reservation_expired(
                    previous_text, now=now
                ) or _is_owner_or_token_match(
                    previous_text,
                    user=user,
                    reservation_token=token,
                ):
                    release_previous = True

        queryset = AvailableText.objects.select_for_update(skip_locked=True).filter(
            status=TextAvailabilityStatus.AVAILABLE
        )
        if modality_value is not None:
            # Exclude texts already donated for this modality.
            queryset = queryset.exclude(donated_modalities__contains=[modality_value])
        if replace_uuid:
            queryset = queryset.exclude(pk=replace_uuid)
        # Randomized selection avoids repeatedly cycling through the same
        # oldest entries when users request "change text" multiple times.
        next_text = queryset.order_by("?").first()
        if next_text is None:
            raise NoAvailableTextError()

        if previous_text and release_previous:
            _set_available(previous_text)

        next_text.status = TextAvailabilityStatus.RESERVED
        next_text.reserved_by = user if user and user.is_authenticated else None
        next_text.reserved_at = now
        next_text.reservation_token = None if user and user.is_authenticated else token
        next_text.reservation_modality = modality_value
        next_text.save(
            update_fields=[
                "status",
                "reserved_by",
                "reserved_at",
                "reservation_token",
                "reservation_modality",
                "updated_at",
            ]
        )
        return next_text, token


def lock_text_for_pending_submission(
    *,
    text_id,
    user,
    reservation_token: str | None = None,
    modality: str | None = None,
) -> AvailableText:
    now = timezone.now()
    token = _normalize_token(reservation_token)
    modality_value = _normalize_modality(modality)
    error_message = None

    with transaction.atomic():
        text = AvailableText.objects.select_for_update().filter(pk=text_id).first()
        if text is None:
            error_message = "Selected source text no longer exists."
        elif text.status != TextAvailabilityStatus.RESERVED:
            error_message = "Selected source text is no longer reservable. Please refresh and choose another text."
        elif is_reservation_expired(text, now=now):
            _set_available(text)
            error_message = (
                "Your reserved text expired. Please refresh and choose a new text."
            )
        elif not _is_owner_or_token_match(text, user=user, reservation_token=token):
            error_message = "Selected source text is reserved by another user. Please refresh and choose another text."
        elif (
            modality_value is not None
            and text.reservation_modality is not None
            and text.reservation_modality != modality_value
        ):
            error_message = (
                "Reserved text was held for a different donation type. "
                "Please refresh and choose another text."
            )
        elif (
            modality_value is not None
            and modality_value in (text.donated_modalities or [])
        ):
            error_message = (
                "This text has already been donated as "
                f"{DonationModality(modality_value).label.lower()}."
            )
        else:
            # If we know the modality, stamp it onto the reservation so the
            # accept path knows which modality to mark as donated.
            if (
                modality_value is not None
                and text.reservation_modality != modality_value
            ):
                text.reservation_modality = modality_value
                text.save(update_fields=["reservation_modality", "updated_at"])
            _set_locked(text)
            return text

    raise TextReservationError(error_message)


def apply_text_status_from_submission_review(
    text: AvailableText | None,
    status_value: str,
    *,
    modality: str | None = None,
):
    if text is None:
        return

    if status_value == SubmissionStatus.ACCEPTED:
        modality_value = _normalize_modality(modality) or text.reservation_modality
        if modality_value is None:
            # Backstop: no modality information available. Treat as a generic
            # consume to preserve legacy behavior - the text leaves the pool
            # entirely. This branch only fires for reviews of submissions
            # made before this migration existed.
            text.status = TextAvailabilityStatus.CONSUMED
            text.reserved_by = None
            text.reserved_at = None
            text.reservation_token = None
            text.reservation_modality = None
            text.save(
                update_fields=[
                    "status",
                    "reserved_by",
                    "reserved_at",
                    "reservation_token",
                    "reservation_modality",
                    "updated_at",
                ]
            )
            return
        _mark_donated_and_retire(text, modality_value)
        return

    if status_value == SubmissionStatus.REJECTED:
        _set_available(text)
        return

    if status_value == SubmissionStatus.PENDING:
        _set_locked(text)
