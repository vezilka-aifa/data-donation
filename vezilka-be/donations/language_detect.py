"""Language detection for the public-donation Macedonian gate.

The corpus must be Macedonian, so donated TEXT (and any media caption/transcript)
is gated on a detector here. Uses **Lingua**: its n-gram models are bundled in
the wheel (no runtime download) and it separates Macedonian from the closely
related South-Slavic Cyrillic languages — which `langid`/`py3langid` could not
(they classify Macedonian as Serbian).

The detector is built lazily with a curated language subset to bound per-process
memory. The subset only needs to *contain* the languages we might plausibly see;
anything outside it can't be mistaken for Macedonian, which is all the gate
requires. Tests monkeypatch `is_macedonian`, so the dependency isn't needed to
run the suite.

Media without any text can't be verified from bytes (no ASR/OCR in this hop) and
is NOT gated by this module — see donations/views_public.
"""

import logging

logger = logging.getLogger(__name__)

MACEDONIAN = "mk"

_detector = None

# Macedonian + confusable Cyrillic/Balkan neighbours + common majors. Kept small
# to bound memory; extend if legitimate Macedonian text is being misdetected.
_LANGUAGE_NAMES = (
    "MACEDONIAN",
    "SERBIAN",
    "BULGARIAN",
    "RUSSIAN",
    "UKRAINIAN",
    "BELARUSIAN",
    "ALBANIAN",
    "TURKISH",
    "GREEK",
    "CROATIAN",
    "BOSNIAN",
    "SLOVENE",
    "ENGLISH",
    "GERMAN",
    "FRENCH",
    "ITALIAN",
)


def _get_detector():
    global _detector
    if _detector is None:
        # Lazy: only import/build when the gate actually runs (heavy).
        from lingua import Language, LanguageDetectorBuilder

        languages = [
            getattr(Language, name)
            for name in _LANGUAGE_NAMES
            if hasattr(Language, name)
        ]
        _detector = LanguageDetectorBuilder.from_languages(*languages).build()
    return _detector


def detect_language(text: str) -> tuple[str, float]:
    """Return ``(iso639-1 lang, confidence 0..1)``. Returns ``("", 0.0)`` when
    the input is empty or detection is unavailable — callers treat that as
    "not verified" and reject (fail safe: no junk enters the corpus)."""
    cleaned = (text or "").strip()
    if not cleaned:
        return "", 0.0
    try:
        values = _get_detector().compute_language_confidence_values(cleaned)
        if not values:
            return "", 0.0
        top = values[0]  # highest-confidence first
        return top.language.iso_code_639_1.name.lower(), float(top.value)
    except Exception:  # dependency missing or model error → not verified
        logger.exception("language detection unavailable")
        return "", 0.0


def is_macedonian(text: str, min_confidence: float) -> tuple[bool, str, float]:
    """``(passed, detected_lang, confidence)``. Passes only when the detector
    says Macedonian at or above ``min_confidence``."""
    lang, conf = detect_language(text)
    return (lang == MACEDONIAN and conf >= min_confidence), lang, conf
