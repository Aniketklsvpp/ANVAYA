"""Indian DID, SIP URI, and caller-ID normalization helpers (never logs private numbers)."""

from __future__ import annotations

import re

# Matches SIP/SIPS URIs with optional display name and URI parameters, e.g.:
# `sip:+918040001100@example.sip.livekit.cloud` or
# `"Caller" <sips:+919845001122@sip.exotel.in:5061;transport=tls>`
_SIP_URI_RE = re.compile(
    r'^(?:(?:"[^"]*"|[^<"]*?)\s*)?<?sips?:([^@>;]+)@([A-Za-z0-9.\-:]+)(?:[>;][^>]*)?>?$',
    re.IGNORECASE,
)
_TEL_URI_RE = re.compile(r"^<?tel:([^>;\s]+)(?:[>;][^>]*)?>?$", re.IGNORECASE)
_SAFE_USER_TOKEN_RE = re.compile(r"^[A-Za-z0-9+*._\-\s()]{2,64}$")
_WITHHELD_MARKERS = frozenset(
    {
        "anonymous",
        "unknown",
        "restricted",
        "private",
        "withheld",
        "unavailable",
        "blocked",
        "hidden",
    }
)


def extract_sip_identity(raw: str | None) -> tuple[str | None, str | None]:
    """Separate user/number token from SIP host while rejecting malformed markup/control inputs."""
    if not raw:
        return None, None
    cleaned = raw.strip()
    if not cleaned:
        return None, None

    sip_match = _SIP_URI_RE.match(cleaned)
    if sip_match:
        user_part = sip_match.group(1).strip()
        host_part = sip_match.group(2).strip().lower()
        if ";" in user_part:
            user_part = user_part.split(";", 1)[0].strip()
        if not user_part or not _SAFE_USER_TOKEN_RE.fullmatch(user_part):
            return None, host_part
        return user_part, host_part

    tel_match = _TEL_URI_RE.match(cleaned)
    if tel_match:
        tel_part = tel_match.group(1).strip()
        if ";" in tel_part:
            tel_part = tel_part.split(";", 1)[0].strip()
        return (tel_part or None), None

    return cleaned, None


def strip_sip_uri_user(raw: str) -> str:
    """Extract the user/number part from a SIP/tel URI or return trimmed input."""
    user_part, _host = extract_sip_identity(raw)
    if user_part is not None:
        return user_part
    return raw.strip()


def normalize_indian_phone(raw: str | None) -> str | None:
    """Normalize common Indian phone/DID inputs (+91, 91, 0091, 0, 10-digit) to +91 E.164."""
    if not raw:
        return None
    user_part, sip_host = extract_sip_identity(raw)
    if user_part is None:
        # Unparseable or unsafe SIP user token when SIP host was present
        return None if sip_host is not None else raw.strip() or None
    if user_part.casefold() in _WITHHELD_MARKERS:
        return user_part.casefold()

    digits = re.sub(r"[\s\-()]+", "", user_part)
    if re.fullmatch(r"\+[1-9]\d{7,14}", digits):
        return digits
    if re.fullmatch(r"0091\d{10}", digits):
        return f"+91{digits[4:]}"
    if re.fullmatch(r"00[1-9]\d{7,14}", digits):
        return f"+{digits[2:]}"
    if re.fullmatch(r"91\d{10}", digits):
        return f"+{digits}"
    if re.fullmatch(r"0\d{10}", digits):
        return f"+91{digits[1:]}"
    if re.fullmatch(r"\d{10}", digits):
        return f"+91{digits}"
    return user_part


def sanitize_caller_id(raw: str | None) -> tuple[str | None, str]:
    """Validate/normalize untrusted caller CLI safely. Returns `(normalized_cli, status_tag)`."""
    if raw is None or not raw.strip():
        return None, "MISSING"
    user_part, _host = extract_sip_identity(raw)
    if user_part is None:
        return None, "MALFORMED"
    if user_part.casefold() in _WITHHELD_MARKERS:
        return None, "WITHHELD"
    normalized = normalize_indian_phone(raw)
    if normalized and re.fullmatch(r"\+[1-9]\d{7,14}", normalized):
        return normalized, "VALID"
    return None, "MALFORMED"


def sanitize_dialed_number(raw: str | None) -> str | None:
    """Normalize a dialed number/SIP URI to a compact identifier suitable for CallSession storage."""
    if not raw or not raw.strip():
        return None
    normalized = normalize_indian_phone(raw)
    if normalized and re.fullmatch(r"\+[1-9]\d{7,14}", normalized):
        return normalized
    user_part, _host = extract_sip_identity(raw)
    if user_part and _SAFE_USER_TOKEN_RE.fullmatch(user_part):
        return user_part[:32]
    return None


def did_lookup_candidates(raw_did: str) -> list[str]:
    """Return ordered lookup candidates for matching seeded/configured `InboundNumber` rows."""
    cleaned = raw_did.strip()
    user_part, _host = extract_sip_identity(cleaned)
    normalized = normalize_indian_phone(cleaned)
    ordered: list[str] = []
    for item in (cleaned, user_part, normalized):
        if item and item not in ordered:
            ordered.append(item)
    if normalized and normalized.startswith("+91") and len(normalized) == 13:
        local10 = normalized[3:]
        for variant in (f"91{local10}", f"0{local10}", f"0091{local10}", local10):
            if variant not in ordered:
                ordered.append(variant)
    return ordered
