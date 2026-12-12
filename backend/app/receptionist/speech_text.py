"""Speech-oriented text normalization and natural sentence segmentation for ANVAYA TTS."""

from __future__ import annotations

import re
from datetime import date

_MONTHS_EN: tuple[str, ...] = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
_MONTHS_HI: tuple[str, ...] = (
    "जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून",
    "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर",
)
_MONTHS_KN: tuple[str, ...] = (
    "ಜನವರಿ", "ಫೆಬ್ರವರಿ", "ಮಾರ್ಚ್", "ಏಪ್ರಿಲ್", "ಮೇ", "ಜೂನ್",
    "ಜುಲೈ", "ಆಗಸ್ಟ್", "ಸೆಪ್ಟೆಂಬರ್", "ಅಕ್ಟೋಬರ್", "ನವೆಂಬರ್", "ಡಿಸೆಂಬರ್",
)

_BRAND_BY_LANG: dict[str, str] = {
    "en": "Anvaya",
    "hinglish": "Anvaya",
    "hi": "अन्वया",
    "kn": "ಅನ್ವಯ",
    "kanglish": "ಅನ್ವಯ",
}

_DOCTOR_BY_LANG: dict[str, str] = {
    "en": "Doctor ",
    "hinglish": "Doctor ",
    "hi": "डॉक्टर ",
    "kn": "ಡಾಕ್ಟರ್ ",
    "kanglish": "ಡಾಕ್ಟರ್ ",
}

_OPTION_WORD_BY_LANG: dict[str, str] = {
    "en": "Option",
    "hinglish": "Option",
    "hi": "विकल्प",
    "kn": "ಆಯ್ಕೆ",
    "kanglish": "ಆಯ್ಕೆ",
}

_ACRONYM_MAP: dict[str, str] = {
    "OPD": "O P D",
    "ENT": "E N T",
    "ECG": "E C G",
    "MRI": "M R I",
    "ICU": "I C U",
    "OT": "O T",
    "BP": "B P",
    "CT": "C T",
    "OTP": "O T P",
    "MRN": "M R N",
}

_SEEDED_TERMS_HI: tuple[tuple[str, str], ...] = (
    ("Meenakshi Rao", "मीनाक्षी राव"),
    ("Arjun Verma", "अर्जुन वर्मा"),
    ("Kavita Iyer", "कविता अय्यर"),
    ("Rohan Deshmukh", "रोहन देशमुख"),
    ("Kavya Nair", "काव्या नायर"),
    ("General Medicine", "जनरल मेडिसिन"),
    ("Diagnostics & Lab", "डायग्नोस्टिक्स और लैब"),
    ("Diagnostics and Lab", "डायग्नोस्टिक्स और लैब"),
    ("Cardiology", "कार्डियोलॉजी"),
    ("Orthopedics", "ऑर्थोपेडिक्स"),
    ("Bannerghatta Road", "बन्नेरघट्टा रोड"),
)

_SEEDED_TERMS_KN: tuple[tuple[str, str], ...] = (
    ("Meenakshi Rao", "ಮೀನಾಕ್ಷಿ ರಾವ್"),
    ("Arjun Verma", "ಅರ್ಜುನ್ ವರ್ಮಾ"),
    ("Kavita Iyer", "ಕವಿತಾ ಅಯ್ಯರ್"),
    ("Rohan Deshmukh", "ರೋಹನ್ ದೇಶ್‌ಮುಖ್"),
    ("Kavya Nair", "ಕಾವ್ಯಾ ನಾಯರ್"),
    ("General Medicine", "ಜನರಲ್ ಮೆಡಿಸಿನ್"),
    ("Diagnostics & Lab", "ಡಯಾಗ್ನೋಸ್ಟಿಕ್ಸ್ ಮತ್ತು ಲ್ಯಾಬ್"),
    ("Diagnostics and Lab", "ಡಯಾಗ್ನೋಸ್ಟಿಕ್ಸ್ ಮತ್ತು ಲ್ಯಾಬ್"),
    ("Cardiology", "ಕಾರ್ಡಿಯಾಲಜಿ"),
    ("Orthopedics", "ಆರ್ಥೋಪೆಡಿಕ್ಸ್"),
    ("Bannerghatta Road", "ಬನ್ನೇರುಘಟ್ಟ ರೋಡ್"),
)

# Unambiguous Romanized Hindi function words converted to Devanagari for Hinglish TTS
# so hi-IN-SwaraNeural pronounces Hindi grammar naturally while keeping English nouns intact.
_HINGLISH_PHRASES: tuple[tuple[str, str], ...] = (
    ("theek hai", "ठीक है"),
    ("thik hai", "ठीक है"),
    ("ke saath", "के साथ"),
    ("kar doon", "कर दूँ"),
    ("kar du", "कर दूँ"),
    ("kar sakte hain", "कर सकते हैं"),
    ("kar sakti hoon", "कर सकती हूँ"),
    ("aapka swagat hai", "आपका स्वागत है"),
    ("kaise madad kar", "कैसे मदद कर"),
    ("kya help kar sakti hoon", "क्या help कर सकती हूँ"),
)

_HINGLISH_WORDS: dict[str, str] = {
    "namaste": "नमस्ते",
    "namaskar": "नमस्कार",
    "kripya": "कृपया",
    "dhanyawad": "धन्यवाद",
    "shukriya": "शुक्रिया",
    "aapka": "आपका",
    "aapki": "आपकी",
    "aapko": "आपको",
    "aap": "आप",
    "main": "मैं",
    "mujhe": "मुझे",
    "hum": "हम",
    "yeh": "यह",
    "woh": "वह",
    "kya": "क्या",
    "kaise": "कैसे",
    "kab": "कब",
    "kahan": "कहाँ",
    "kal": "कल",
    "aaj": "आज",
    "parso": "परसों",
    "subah": "सुबह",
    "shaam": "शाम",
    "baje": "बजे",
    "mein": "में",
    "se": "से",
    "ka": "का",
    "ki": "की",
    "ke": "के",
    "ko": "को",
    "aur": "और",
    "ya": "या",
    "hai": "है",
    "hain": "हैं",
    "hoon": "हूँ",
    "haan": "हाँ",
    "nahi": "नहीं",
    "nahin": "नहीं",
    "madad": "मदद",
    "swagat": "स्वागत",
    "upalabdha": "उपलब्ध",
    "samay": "समय",
    "tarikh": "तारीख",
}

_ISO_DATE_RE = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b")
_TIME_24_RE = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})(?!\s*(?:AM|PM|am|pm)\b)")
_DR_RE = re.compile(r"\bDr\.?\s+")
_ANVAYA_RE = re.compile(r"\bANVAYA\b")
_ACRONYM_RE = re.compile(r"\b(" + "|".join(_ACRONYM_MAP.keys()) + r")\b")
_REF_ID_RE = re.compile(r"\b([A-Z]{2,5})-(\d{4})-([A-Z0-9]{4,8})\b")
_LIST_ITEM_RE = re.compile(r"(?:^|;\s*|(?<=[.?!।])\s+|\n\s*)(\d+)\.\s+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+")


def _spoken_date(match: re.Match[str], lang: str) -> str:
    try:
        parsed = date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return match.group(0)
    months = _MONTHS_HI if lang == "hi" else _MONTHS_KN if lang in {"kn", "kanglish"} else _MONTHS_EN
    return f"{parsed.day} {months[parsed.month - 1]} {parsed.year}"


def _spoken_time(match: re.Match[str], lang: str) -> str:
    hour = int(match.group(1))
    minute = int(match.group(2))
    if hour > 23 or minute > 59:
        return match.group(0)
    min_part = "" if minute == 0 else f":{minute:02d}"
    hour12 = hour % 12 or 12
    if lang == "hi":
        period = "सुबह" if hour < 12 else "दोपहर" if hour < 16 else "शाम"
        return f"{period} {hour12}{min_part}"
    if lang in {"kn", "kanglish"}:
        period = "ಬೆಳಗ್ಗೆ" if hour < 12 else "ಮಧ್ಯಾಹ್ನ" if hour < 16 else "ಸಂಜೆ"
        return f"{period} {hour12}{min_part}"
    suffix = "AM" if hour < 12 else "PM"
    return f"{hour12}{min_part} {suffix}"


def _spoken_ref_id(match: re.Match[str]) -> str:
    prefix, year, suffix = match.groups()
    spoken_prefix = " ".join(prefix)
    spoken_suffix = " ".join(suffix)
    return f"{spoken_prefix}, {year}, {spoken_suffix}"


def _apply_hinglish_pronunciation(text: str) -> str:
    updated = text
    for src, dst in _HINGLISH_PHRASES:
        updated = re.sub(rf"\b{re.escape(src)}\b", dst, updated, flags=re.IGNORECASE)
    for src, dst in _HINGLISH_WORDS.items():
        updated = re.sub(rf"\b{re.escape(src)}\b", dst, updated, flags=re.IGNORECASE)
    return updated


def _localize_seeded_terms(text: str, lang: str) -> str:
    table = _SEEDED_TERMS_HI if lang == "hi" else _SEEDED_TERMS_KN if lang in {"kn", "kanglish"} else ()
    updated = text
    for src, dst in table:
        updated = re.sub(rf"\b{re.escape(src)}\b", dst, updated, flags=re.IGNORECASE)
    return updated


def prepare_text_for_speech(
    text: str,
    language: str = "en",
    *,
    transliterate_hinglish: bool = True,
) -> str:
    """Normalize text for warm, clear receptionist speech without changing clinical meaning."""
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return ""

    lang = (language or "en").strip().lower()
    if lang not in {"en", "hi", "kn", "hinglish", "kanglish"}:
        lang = "en"

    cleaned = re.sub(r"[`*_]+", "", cleaned)
    cleaned = cleaned.replace("·", ", ").replace("•", ", ")
    cleaned = re.sub(r"\s*/\s*", " or " if lang == "en" else ", ", cleaned)

    option_word = _OPTION_WORD_BY_LANG.get(lang, "Option")
    cleaned = _LIST_ITEM_RE.sub(lambda m: f". {option_word} {m.group(1)}, ", cleaned).lstrip(". ")
    cleaned = cleaned.replace("; ", ". ").replace(";", ", ")

    cleaned = _ISO_DATE_RE.sub(lambda m: _spoken_date(m, lang), cleaned)
    cleaned = _TIME_24_RE.sub(lambda m: _spoken_time(m, lang), cleaned)
    cleaned = _REF_ID_RE.sub(_spoken_ref_id, cleaned)
    cleaned = _DR_RE.sub(_DOCTOR_BY_LANG.get(lang, "Doctor "), cleaned)
    cleaned = _ANVAYA_RE.sub(_BRAND_BY_LANG.get(lang, "Anvaya"), cleaned)
    cleaned = _ACRONYM_RE.sub(lambda m: _ACRONYM_MAP[m.group(1)], cleaned)
    cleaned = _localize_seeded_terms(cleaned, lang)

    if lang == "hinglish" and transliterate_hinglish:
        cleaned = _apply_hinglish_pronunciation(cleaned)

    cleaned = re.sub(r"\s+([,.?!।])", r"\1", cleaned)
    cleaned = re.sub(r"([,.?!।]){2,}", r"\1", cleaned)
    return " ".join(cleaned.split())


def segment_speech_sentences(text: str, *, max_chars: int = 240) -> list[str]:
    """Split speech into short, natural sentence chunks suitable for streaming TTS."""
    normalized = " ".join(text.strip().split())
    if not normalized:
        return []
    raw_parts = [part.strip() for part in _SENTENCE_SPLIT_RE.split(normalized) if part.strip()]
    if not raw_parts:
        return [normalized]

    chunks: list[str] = []
    buffer = ""
    for part in raw_parts:
        if not buffer:
            buffer = part
        elif len(buffer) + 1 + len(part) <= max_chars and len(buffer) < 28:
            buffer = f"{buffer} {part}"
        else:
            chunks.append(buffer)
            buffer = part
    if buffer:
        chunks.append(buffer)
    return chunks
