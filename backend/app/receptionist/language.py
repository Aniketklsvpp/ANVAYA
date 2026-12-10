"""Shared multilingual language normalization and turn-level detection for local receptionist."""

import re
from dataclasses import dataclass
from typing import Literal

SupportedBaseLanguage = Literal["en", "hi", "kn"]
DetectedLanguage = Literal["en", "hi", "kn", "hinglish", "kanglish"]

SUPPORTED_BASE_LANGUAGES: frozenset[str] = frozenset({"en", "hi", "kn"})
SUPPORTED_STT_HINTS: frozenset[str] = frozenset({"en", "hi", "kn", "auto"})

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")

_HINGLISH_MARKERS = frozenset(
    {
        "namaste", "namaskar", "haan", "hanji", "ji", "nahi", "nahin", "kya",
        "kaise", "kaisa", "kab", "kahan", "kaun", "chahiye", "chahta", "chahti",
        "karna", "karwana", "batao", "bataiye", "madad", "dhanyawad", "shukriya",
        "theek", "thik", "accha", "achha", "kal", "aaj", "parso", "subah",
        "shaam", "mera", "meri", "mere", "mujhe", "humko", "aap", "aapka",
        "kripya", "dawai", "dard", "bukhar", "tabiyat", "insaan", "seene", "saans",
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

_ENGLISH_RECEPTION_WORDS = frozenset(
    {
        "appointment", "book", "schedule", "reschedule", "cancel", "doctor",
        "department", "timing", "hours", "reception", "human", "staff",
        "confirm", "yes", "no", "please", "hello", "hi", "hey", "today", "tomorrow",
    }
)


@dataclass(frozen=True)
class TurnLanguageResolution:
    detected_language: DetectedLanguage
    session_language: SupportedBaseLanguage
    explicit_switch: bool
    confidence: float
    needs_clarification: bool = False


def normalize_base_language(language: str | None) -> SupportedBaseLanguage:
    """Map supported language tags/code-switched variants to canonical en/hi/kn."""
    raw = (language or "en").strip().lower()
    if raw in {"hi", "hinglish", "hi-in"}:
        return "hi"
    if raw in {"kn", "kanglish", "kn-in"}:
        return "kn"
    if raw in {"en", "en-in", "en-us", "en-gb"}:
        return "en"
    raise ValueError(
        f"Unsupported language '{language}'. Supported languages are: en, hi, kn, hinglish, kanglish."
    )


def normalize_call_language(language: str | None) -> DetectedLanguage:
    """Normalize call-level language tag preserving hinglish and kanglish for supervisor visibility."""
    raw = (language or "en").strip().lower()
    if raw == "hinglish":
        return "hinglish"
    if raw == "kanglish":
        return "kanglish"
    return normalize_base_language(raw)


def detect_explicit_language_switch(text: str) -> DetectedLanguage | None:
    """Return the requested language only when the caller explicitly asks to switch."""
    cleaned = " ".join(text.casefold().split())
    if any(phrase in cleaned for phrase in ("speak in hinglish", "switch to hinglish", "hinglish please")):
        return "hinglish"
    if any(phrase in cleaned for phrase in ("speak in kanglish", "switch to kanglish", "kanglish please")):
        return "kanglish"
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
        return "kn"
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
        return "hi"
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
        return "en"
    return None


def resolve_turn_language(
    text: str,
    *,
    current_language: SupportedBaseLanguage,
    requested_language: str | None = None,
) -> TurnLanguageResolution:
    """Resolve utterance language & session language cleanly while preventing false flips."""
    session_lang: SupportedBaseLanguage = (
        normalize_base_language(requested_language) if requested_language else current_language
    )
    explicit = detect_explicit_language_switch(text)
    if explicit is not None:
        return TurnLanguageResolution(
            detected_language=explicit,
            session_language=normalize_base_language(explicit),
            explicit_switch=True,
            confidence=0.98,
        )

    cleaned = text.strip()
    if not cleaned:
        return TurnLanguageResolution(
            detected_language=session_lang,
            session_language=session_lang,
            explicit_switch=False,
            confidence=0.3,
            needs_clarification=True,
        )

    has_kn = bool(_KANNADA_RE.search(cleaned))
    has_hi = bool(_DEVANAGARI_RE.search(cleaned))
    ascii_tokens = re.findall(r"[a-zA-Z]+", cleaned.lower())
    hi_hits = sum(1 for t in ascii_tokens if t in _HINGLISH_MARKERS)
    kn_hits = sum(1 for t in ascii_tokens if t in _KANGLISH_MARKERS)
    en_hits = sum(1 for t in ascii_tokens if t in _ENGLISH_RECEPTION_WORDS)

    if has_kn:
        mixed = bool(ascii_tokens or has_hi)
        return TurnLanguageResolution(
            detected_language="kanglish" if mixed else "kn",
            session_language="kn",
            explicit_switch=False,
            confidence=0.95 if not mixed else 0.9,
        )

    if has_hi:
        mixed = len(ascii_tokens) >= 2 or en_hits > 0
        return TurnLanguageResolution(
            detected_language="hinglish" if mixed else "hi",
            session_language="hi",
            explicit_switch=False,
            confidence=0.95 if not mixed else 0.9,
        )

    if kn_hits >= 2 or (kn_hits == 1 and en_hits > 0 and len(ascii_tokens) >= 3):
        return TurnLanguageResolution(
            detected_language="kanglish",
            session_language="kn",
            explicit_switch=False,
            confidence=0.86,
        )

    if hi_hits >= 2 or (hi_hits == 1 and en_hits > 0 and len(ascii_tokens) >= 3):
        return TurnLanguageResolution(
            detected_language="hinglish",
            session_language="hi",
            explicit_switch=False,
            confidence=0.86,
        )

    if kn_hits > 0 or hi_hits > 0:
        return TurnLanguageResolution(
            detected_language=session_lang,
            session_language=session_lang,
            explicit_switch=False,
            confidence=0.55,
        )

    # Do not mistake 1-2 short English words (e.g. "Cardiology", "ok", "10 am")
    # or punctuation/digits for a full switch away from an active Hindi/Kannada session.
    if session_lang in {"hi", "kn"} and len(ascii_tokens) <= 3:
        return TurnLanguageResolution(
            detected_language="kanglish" if session_lang == "kn" else "hinglish",
            session_language=session_lang,
            explicit_switch=False,
            confidence=0.65,
        )

    # Check non-Latin unknown scripts (neither Devanagari, Kannada, nor ASCII words)
    has_other_alpha = any(ch.isalpha() for ch in cleaned) and not ascii_tokens
    if has_other_alpha:
        return TurnLanguageResolution(
            detected_language=session_lang,
            session_language=session_lang,
            explicit_switch=False,
            confidence=0.25,
            needs_clarification=True,
        )

    # Keep user's explicit UI-selected language if they just sent digits/punctuation
    if not ascii_tokens:
        return TurnLanguageResolution(
            detected_language=session_lang,
            session_language=session_lang,
            explicit_switch=False,
            confidence=0.4,
            needs_clarification=len(cleaned) <= 1,
        )

    return TurnLanguageResolution(
        detected_language="en",
        session_language=session_lang if requested_language is not None else "en",
        explicit_switch=False,
        confidence=0.85,
    )
