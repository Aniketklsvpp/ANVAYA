"""Multilingual language detection across English, Hindi, Kannada, Hinglish, and Kanglish."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class LanguageMode(str, Enum):
    ENGLISH = "en"
    HINDI = "hi"
    KANNADA = "kn"
    HINGLISH = "hinglish"
    KANGLISH = "kanglish"


_NON_EMERGENCY_MEDICAL_DEPARTMENTS_RE = re.compile(
    r"\b(?:general|internal|family|sports|preventive|pediatric|community)\s+medicine\b",
    re.IGNORECASE,
)


def strip_non_emergency_medical_departments(text: str) -> str:
    """Remove standard non-emergency department names so 'General Medicine' is not misread as a prescription request."""
    return _NON_EMERGENCY_MEDICAL_DEPARTMENTS_RE.sub(" ", text)


def language_mode_from_value(
    value: str | LanguageMode | None,
    default: LanguageMode | None = LanguageMode.ENGLISH,
) -> LanguageMode | None:
    """Normalize stored language tags to a supported conversation mode."""
    if isinstance(value, LanguageMode):
        return value
    aliases = {
        "en-in": LanguageMode.ENGLISH,
        "en-us": LanguageMode.ENGLISH,
        "en-gb": LanguageMode.ENGLISH,
        "hi-in": LanguageMode.HINDI,
        "kn-in": LanguageMode.KANNADA,
    }
    normalized = (value or "").strip().lower()
    if normalized in aliases:
        return aliases[normalized]
    try:
        return LanguageMode(normalized)
    except ValueError:
        return default


def base_language_code(language: str | LanguageMode) -> str:
    """Return the truthful SAPI/Whisper base language for a conversation mode."""
    mode = language_mode_from_value(language)
    if mode is None:
        return "en"
    if mode in {LanguageMode.HINDI, LanguageMode.HINGLISH}:
        return "hi"
    if mode in {LanguageMode.KANNADA, LanguageMode.KANGLISH}:
        return "kn"
    return "en"


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")

_HINGLISH_MARKERS = frozenset(
    {
        "namaste", "namaskar", "haan", "hanji", "ji", "nahi", "nahin", "kya",
        "kaise", "kaisa", "kab", "kahan", "kaun", "chahiye", "chahta", "chahti",
        "karna", "karwana", "karwa", "batao", "bataiye", "batayein", "madad",
        "dhanyawad", "shukriya", "theek", "thik", "accha", "achha", "kal", "aaj",
        "parso", "subah", "shaam", "mera", "meri", "mere", "mujhe", "humko",
        "aap", "aapka", "kripya", "dawai", "dard", "bukhar", "tabiyat",
        "insaan", "seene", "saans", "chhati",
    }
)

_KANGLISH_MARKERS = frozenset(
    {
        "namaskara", "nange", "nanage", "nanna", "beku", "maadi", "madi",
        "madabeku", "aagtilla", "agtilla", "naale", "nale", "ivattu", "evattu",
        "naaliddu", "nodabeku", "nodbeku", "jothe", "mathadbeku", "maathadbeku",
        "houdu", "illa", "dayavittu", "sari", "novu", "ede", "edeyalli",
        "usiradoke", "usiradalu", "usiru", "jwara", "jvara", "kemmu", "hosa",
        "munche", "kannada", "kannadadalli",
    }
)

_ENGLISH_MEDICAL_RECEPTION_WORDS = frozenset(
    {
        "appointment", "book", "schedule", "reschedule", "cancel", "doctor",
        "department", "timing", "timings", "reception", "human", "staff",
        "transfer", "confirm", "yes", "no", "please", "hello", "hi",
        "morning", "evening", "today", "tomorrow",
    }
)


@dataclass(frozen=True)
class LanguageDetectionResult:
    mode: LanguageMode
    confidence: float
    has_devanagari: bool
    is_code_switched: bool
    has_kannada: bool = False
    explicit_switch: bool = False


def detect_explicit_language_request(text: str) -> LanguageMode | None:
    """Detect explicit caller request to switch conversation language."""
    cleaned = " ".join(text.casefold().split())
    if any(phrase in cleaned for phrase in ("speak in kanglish", "switch to kanglish", "kanglish please")):
        return LanguageMode.KANGLISH
    if any(phrase in cleaned for phrase in ("speak in hinglish", "switch to hinglish", "hinglish please")):
        return LanguageMode.HINGLISH
    if any(
        phrase in cleaned
        for phrase in (
            "speak in kannada",
            "switch to kannada",
            "kannada please",
            "kannadadalli",
            "ಕನ್ನಡದಲ್ಲಿ",
            "ಕನ್ನಡ ಬೇಕು",
        )
    ):
        return LanguageMode.KANNADA
    if any(
        phrase in cleaned
        for phrase in (
            "speak in hindi",
            "switch to hindi",
            "hindi please",
            "hindi mein",
            "hindi me baat",
            "हिंदी में",
            "हिन्दी में",
        )
    ):
        return LanguageMode.HINDI
    if any(
        phrase in cleaned
        for phrase in (
            "speak in english",
            "switch to english",
            "english please",
            "in english",
            "ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ",
            "अंग्रेजी में",
        )
    ):
        return LanguageMode.ENGLISH
    return None


def detect_language(
    text: str, previous_mode: LanguageMode = LanguageMode.ENGLISH
) -> LanguageDetectionResult:
    """Detect English, Hindi, Kannada, Hinglish, or Kanglish (code-switched) speech.

    Preserves `previous_mode` on very short/ambiguous utterances (e.g., "ok", "10 am",
    or single English words embedded inside an active Hindi/Kannada conversation).
    """
    cleaned = text.strip()
    if not cleaned:
        return LanguageDetectionResult(
            mode=previous_mode,
            confidence=0.5,
            has_devanagari=False,
            is_code_switched=previous_mode in {LanguageMode.HINGLISH, LanguageMode.KANGLISH},
            has_kannada=previous_mode == LanguageMode.KANNADA,
        )

    explicit = detect_explicit_language_request(cleaned)
    if explicit is not None:
        return LanguageDetectionResult(
            mode=explicit,
            confidence=0.98,
            has_devanagari=bool(_DEVANAGARI_RE.search(cleaned)),
            is_code_switched=False,
            has_kannada=bool(_KANNADA_RE.search(cleaned)),
            explicit_switch=True,
        )

    has_devanagari = bool(_DEVANAGARI_RE.search(cleaned))
    has_kannada = bool(_KANNADA_RE.search(cleaned))
    tokens = re.findall(r"[a-zA-Z]+", cleaned.lower())
    hinglish_hits = sum(1 for t in tokens if t in _HINGLISH_MARKERS)
    kanglish_hits = sum(1 for t in tokens if t in _KANGLISH_MARKERS)
    english_hits = sum(1 for t in tokens if t in _ENGLISH_MEDICAL_RECEPTION_WORDS)

    if has_kannada:
        if english_hits > 0 or len(tokens) >= 1 or has_devanagari or hinglish_hits > 0:
            return LanguageDetectionResult(
                mode=LanguageMode.KANGLISH,
                confidence=0.9,
                has_devanagari=has_devanagari,
                is_code_switched=True,
                has_kannada=True,
            )
        return LanguageDetectionResult(
            mode=LanguageMode.KANNADA,
            confidence=0.95,
            has_devanagari=False,
            is_code_switched=False,
            has_kannada=True,
        )

    if has_devanagari:
        if english_hits > 0 or len(tokens) >= 2:
            return LanguageDetectionResult(
                mode=LanguageMode.HINGLISH,
                confidence=0.9,
                has_devanagari=True,
                is_code_switched=True,
                has_kannada=False,
            )
        return LanguageDetectionResult(
            mode=LanguageMode.HINDI,
            confidence=0.95,
            has_devanagari=True,
            is_code_switched=False,
            has_kannada=False,
        )

    if kanglish_hits > 0 and (
        kanglish_hits >= 2 or (kanglish_hits == 1 and english_hits > 0 and len(tokens) >= 3)
    ):
        return LanguageDetectionResult(
            mode=LanguageMode.KANGLISH,
            confidence=0.88 if english_hits > 0 or hinglish_hits > 0 else 0.84,
            has_devanagari=False,
            is_code_switched=True,
            has_kannada=False,
        )

    if hinglish_hits >= 2 or (hinglish_hits == 1 and english_hits > 0 and len(tokens) >= 3):
        return LanguageDetectionResult(
            mode=LanguageMode.HINGLISH,
            confidence=0.88,
            has_devanagari=False,
            is_code_switched=True,
            has_kannada=False,
        )

    if hinglish_hits > 0 or kanglish_hits > 0:
        return LanguageDetectionResult(
            mode=previous_mode,
            confidence=0.55,
            has_devanagari=False,
            is_code_switched=previous_mode in {LanguageMode.HINGLISH, LanguageMode.KANGLISH},
            has_kannada=False,
        )

    # Preserve non-English active session if caller inserts short English/numeric tokens
    if (
        previous_mode in {LanguageMode.KANNADA, LanguageMode.KANGLISH, LanguageMode.HINDI, LanguageMode.HINGLISH}
        and len(tokens) <= 2
    ):
        return LanguageDetectionResult(
            mode=previous_mode,
            confidence=0.6,
            has_devanagari=False,
            is_code_switched=previous_mode in {LanguageMode.HINGLISH, LanguageMode.KANGLISH},
            has_kannada=previous_mode == LanguageMode.KANNADA,
        )

    return LanguageDetectionResult(
        mode=LanguageMode.ENGLISH,
        confidence=0.85 if tokens else 0.55,
        has_devanagari=False,
        is_code_switched=False,
        has_kannada=False,
    )

