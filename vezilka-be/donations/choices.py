from django.db import models


class HandwrittenTextOrigin(models.TextChoices):
    SYSTEM = "system", "System"
    USER = "user", "User"


class SubmissionStatus(models.TextChoices):
    ACCEPTED = "accepted", "Accepted"
    REJECTED = "rejected", "Rejected"
    PENDING = "pending", "Pending"


class TextAvailabilityStatus(models.TextChoices):
    AVAILABLE = "available", "Available"
    RESERVED = "reserved", "Reserved"
    LOCKED = "locked", "Locked"
    CONSUMED = "consumed", "Consumed"


class DonationModality(models.TextChoices):
    AUDIO = "audio", "Audio"
    HANDWRITTEN = "handwritten", "Handwritten"


ALL_MODALITIES = frozenset(DonationModality.values)


class DonationReviewType(models.TextChoices):
    """Which donation pool a community review targets. Maps to the three
    reviewable models (AudioSubmission, HandwrittenSubmission, RawTextDonation)
    via a manual polymorphic (type, id) reference on DonationReview."""

    AUDIO = "audio", "Audio"
    HANDWRITTEN = "handwritten", "Handwritten"
    RAW_TEXT = "raw_text", "Raw text"


class OCRSubmissionStatus(models.TextChoices):
    PROCESSING = "processing", "Processing"
    CANCELLED = "cancelled", "Cancelled"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"
    READY = "ready", "Ready"
    EDITED = "edited", "Edited"


class OcrServiceJobStatus(models.TextChoices):
    """Status of a job submitted through the public OCR-service API (proxied to
    the private OCR engine on the GPU box). Mirrors the engine's own statuses."""

    QUEUED = "queued", "Queued"
    PROCESSING = "processing", "Processing"
    READY = "ready", "Ready"
    FAILED = "failed", "Failed"


class ScannedTextDocumentStatus(models.TextChoices):
    PROCESSING = "processing", "Processing"
    READY = "ready", "Ready"
    ARCHIVED = "archived", "Archived"
    FAILED = "failed", "Failed"


class ScannedTextCheckStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    SUBMITTED = "submitted", "Submitted"
    EXPIRED = "expired", "Expired"
    CANCELLED = "cancelled", "Cancelled"


class Dialect(models.TextChoices):
    """Macedonian source-text dialect.

    `UNKNOWN` (the enum value) and a NULL column are intentionally
    distinct: NULL = "we never asked / legacy row", UNKNOWN = "donor
    explicitly said they don't know". `STANDARD` = the donor said the
    text is in standard Macedonian (the submit overlay's yes/no gate);
    the regional values below are only collected when they answer "no".

    The full canonical list is grouped on the FE for UX (see
    DIALECT_GROUPS in DialogDonationMeta.jsx). Group structure is kept
    out of the enum on purpose - it's a presentation concern. To extend:
    add a value here AND mirror it on the FE side.
    """

    STANDARD = "standard", "Стандарден македонски јазик"
    UNKNOWN = "unknown", "Непознат"

    # Северно наречје - Западна група
    TETOVSKI = "tetovski", "Тетовски (Долнополошки)"
    VRATNICKI = "vratnicki", "Вратнички"
    SKOPSKOCRNOGORSKI = "skopskocrnogorski", "Скопскоцрногорски"
    # Северно наречје - Источна група
    KUMANOVSKI = "kumanovski", "Кумановски"
    KRATOVSKI = "kratovski", "Кратовски"
    KRIVOPALANECKI = "krivopalanecki", "Кривопаланечки"
    OVCEPOLSKI = "ovcepolski", "Овчеполски"

    # Западно наречје - Централна група
    PRILEPSKO_BITOLSKI = "prilepsko_bitolski", "Прилепско-битолски"
    KICEVSKO_PORECKI = "kicevsko_porecki", "Кичевско-поречки"
    SKOPSKO_VELESKI = "skopsko_veleski", "Скопско-велешки"
    # Западно наречје - Западна и северозападна група
    GOSTIVARSKI = "gostivarski", "Гостиварски (Горнополошки)"
    GORANSKI = "goranski", "Горански"
    REKANSKI = "rekanski", "Рекански"
    GALICKI = "galicki", "Галички"
    DEBARSKI = "debarski", "Дебарски"
    DRIMKOLSKO_GOLOBRDSKI = "drimkolsko_golobrdski", "Дримколско-голобрдски"
    VEVCANSKO_RADOSKI = "vevcansko_radoski", "Вевчанско-радошки"
    STRUSKI = "struski", "Струшки"
    OHRIDSKI = "ohridski", "Охридски"
    GORNOPRESPANSKI = "gornoprespanski", "Горнопреспански"
    DOLNOPRESPANSKI = "dolnoprespanski", "Долнопреспански"

    # Источно и јужно наречје - Источна група
    TIKVESKO_MARIOVSKI = "tikvesko_mariovski", "Тиквешко-мариовски"
    STIPSKO_KOCANSKI = "stipsko_kocanski", "Штипско-кочански"
    STRUMICKI = "strumicki", "Струмички"
    MALESEVSKO_PIRINSKI = "malesevsko_pirinski", "Малешевско-пирински"
    # Источно и јужно наречје - Југозападна група
    NESTRAMSKO_KOSTENARSKI = "nestramsko_kostenarski", "Нестрамско-костенарски"
    GORICKI = "goricki", "Горички (Корчански)"
    KOSTURSKI = "kosturski", "Костурски"
    # Источно и јужно наречје - Југоисточна група
    SOLUNSKO_VODENSKI = "solunsko_vodenski", "Солунско-воденски"
    SERSKO_DRAMSKO = "sersko_dramsko", "Серско-драмско-лагадинско-неврокопски"


class PublicContentType(models.TextChoices):
    """Kind of content donated through the public donation API (AI crawlers +
    the browser extension). One PublicDonation table is discriminated by this."""

    TEXT = "text", "Text"
    IMAGE = "image", "Image"
    VIDEO = "video", "Video"
    AUDIO = "audio", "Audio"


class PublicDonationStatus(models.TextChoices):
    """Moderation state of a public donation. Auto-accept pipeline: text is
    decided synchronously (accepted/rejected); media awaiting the async probe /
    checks sits at PENDING first."""

    PENDING = "pending", "Pending"
    ACCEPTED = "accepted", "Accepted"
    REJECTED = "rejected", "Rejected"
