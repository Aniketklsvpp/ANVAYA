"""Multilingual language detection and Hindi-English (Hinglish) code-switching support."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class LanguageMode(str, Enum):
    ENGLISH = "en"
    HINDI = "hi"
    HINGLISH = "hinglish"


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

_HINGLISH_MARKERS = frozenset(
    {
        "namaste",
        "namaskar",
        "haan",
        "hanji",
        "ji",
        "nahi",
        "nahin",
        "kya",
        "kaise",
        "kaisa",
        "kab",
        "kahan",
        "kaun",
        "chahiye",
        "chahta",
        "chahti",
        "karna",
        "karwana",
        "karwa",
        "batao",
        "bataiye",
        "batayein",
        "madad",
        "dhanyawad",
        "shukriya",
        "theek",
        "thik",
        "accha",
        "achha",
        "kal",
        "aaj",
        "parso",
        "subah",
        "shaam",
        "mera",
        "meri",
        "mere",
        "mujhe",
        "humko",
        "aap",
        "aapka",
        "kripya",
        "please",
        "bhai",
        "sir",
        "madam",
        "dawai",
        "dard",
        "bukhar",
        "tabiyat",
    }
)

_ENGLISH_MEDICAL_RECEPTION_WORDS = frozenset(
    {
        "appointment",
        "book",
        "schedule",
        "reschedule",
        "cancel",
        "doctor",
        "department",
        "timing",
        "timings",
        "reception",
        "human",
        "staff",
        "transfer",
        "confirm",
        "yes",
        "no",
        "please",
        "hello",
        "hi",
        "morning",
        "evening",
        "today",
        "tomorrow",
    }
)


@dataclass(frozen=True)
class LanguageDetectionResult:
    mode: LanguageMode
    confidence: float
    has_devanagari: bool
    is_code_switched: bool


def detect_language(
    text: str, previous_mode: LanguageMode = LanguageMode.ENGLISH
) -> LanguageDetectionResult:
    """Detect English, Hindi (Devanagari), or Hinglish (code-switched Hindi-English).

    Preserves `previous_mode` on very short/ambiguous utterances (e.g., "ok", "10 am").
    """
    cleaned = text.strip()
    if not cleaned:
        return LanguageDetectionResult(
            mode=previous_mode,
            confidence=0.5,
            has_devanagari=False,
            is_code_switched=previous_mode == LanguageMode.HINGLISH,
        )

    has_devanagari = bool(_DEVANAGARI_RE.search(cleaned))
    tokens = re.findall(r"[a-zA-Z]+", cleaned.lower())
    hinglish_hits = sum(1 for t in tokens if t in _HINGLISH_MARKERS)
    english_hits = sum(1 for t in tokens if t in _ENGLISH_MEDICAL_RECEPTION_WORDS)

    if has_devanagari:
        if english_hits > 0 or len(tokens) >= 2:
            return LanguageDetectionResult(
                mode=LanguageMode.HINGLISH,
                confidence=0.9,
                has_devanagari=True,
                is_code_switched=True,
            )
        return LanguageDetectionResult(
            mode=LanguageMode.HINDI,
            confidence=0.95,
            has_devanagari=True,
            is_code_switched=False,
        )

    if hinglish_hits > 0 and (english_hits > 0 or len(tokens) > hinglish_hits):
        return LanguageDetectionResult(
            mode=LanguageMode.HINGLISH,
            confidence=0.88,
            has_devanagari=False,
            is_code_switched=True,
        )

    if hinglish_hits > 0:
        return LanguageDetectionResult(
            mode=LanguageMode.HINGLISH,
            confidence=0.82,
            has_devanagari=False,
            is_code_switched=True,
        )

    if len(tokens) <= 1 and cleaned.isdigit():
        return LanguageDetectionResult(
            mode=previous_mode,
            confidence=0.6,
            has_devanagari=False,
            is_code_switched=previous_mode == LanguageMode.HINGLISH,
        )

    return LanguageDetectionResult(
        mode=LanguageMode.ENGLISH,
        confidence=0.85 if tokens else 0.55,
        has_devanagari=False,
        is_code_switched=False,
    )

