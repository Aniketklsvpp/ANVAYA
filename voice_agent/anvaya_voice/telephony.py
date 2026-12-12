"""Provider-independent telephony metadata and transfer interfaces."""

from __future__ import annotations

import importlib.util
import os
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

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


class TransferOutcome(str, Enum):
    NOT_CONFIGURED = "NOT_CONFIGURED"
    REQUESTED = "REQUESTED"
    CONNECTED = "CONNECTED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class CallTelephonyContext:
    external_call_sid: str
    dialed_number: str | None = None
    caller_number: str | None = None
    participant_identity: str | None = None
    livekit_room_name: str | None = None
    sip_call_id: str | None = None
    provider_call_sid: str | None = None
    raw_dialed_identity: str | None = None
    caller_id_status: str = "MISSING"


@dataclass(frozen=True)
class TransferResult:
    outcome: TransferOutcome
    destination: str | None = None
    detail: str = ""


def _metadata_value(context: Any, names: tuple[str, ...]) -> str | None:
    sources: list[Any] = [context]
    sources.extend(
        source
        for source in (
            getattr(context, "metadata", None),
            getattr(context, "attributes", None),
        )
        if source is not None
    )

    remote_participants = getattr(context, "remote_participants", None)
    if isinstance(remote_participants, dict):
        sources.extend(remote_participants.values())
    elif remote_participants is not None:
        try:
            sources.extend(list(remote_participants))
        except TypeError:
            pass

    for source in sources:
        for name in names:
            value = getattr(source, name, None)
            if isinstance(value, str) and value.strip():
                return value.strip()
        metadata = getattr(source, "metadata", None)
        attributes = getattr(source, "attributes", None)
        for mapping in (source if isinstance(source, dict) else None, metadata, attributes):
            if not isinstance(mapping, dict):
                continue
            for name in names:
                value = mapping.get(name)
                if isinstance(value, str) and value.strip():
                    return value.strip()
    return None


def _extract_sip_identity(value: str | None) -> tuple[str | None, str | None]:
    if not value:
        return None, None
    cleaned = value.strip()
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


def normalize_indian_phone(value: str | None) -> str | None:
    """Normalize common Indian phone/DID strings consistently with backend `telephony/phone.py`."""
    if not value:
        return None
    user_part, sip_host = _extract_sip_identity(value)
    if user_part is None:
        return None if sip_host is not None else value.strip() or None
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
    """Validate and normalize untrusted caller ID without rejecting calls on bad/withheld CLI."""
    if raw is None or not raw.strip():
        return None, "MISSING"
    user_part, _host = _extract_sip_identity(raw)
    if user_part is None:
        return None, "MALFORMED"
    if user_part.casefold() in _WITHHELD_MARKERS:
        return None, "WITHHELD"
    normalized = normalize_indian_phone(raw)
    if normalized and re.fullmatch(r"\+[1-9]\d{7,14}", normalized):
        return normalized, "VALID"
    return None, "MALFORMED"


def resolve_call_telephony_context(
    *,
    room_name: str,
    job_context: Any,
    fallback_did_number: str = "",
) -> CallTelephonyContext:
    room = getattr(job_context, "room", None)
    raw_dialed = _metadata_value(
        room,
        (
            "sip.trunkPhoneNumber",
            "sip.toUser",
            "dialed_number",
            "dialedNumber",
            "did_number",
            "called_number",
            "sip_to",
            "sip.toAddress",
            "sip_toAddress",
            "to",
        ),
    )
    dialed_norm = normalize_indian_phone(raw_dialed)
    if not dialed_norm and fallback_did_number:
        dialed_norm = normalize_indian_phone(fallback_did_number)

    raw_caller = _metadata_value(
        room,
        (
            "sip.phoneNumber",
            "sip.fromUser",
            "caller_number",
            "callerNumber",
            "caller_id",
            "sip_from",
            "sip.fromAddress",
            "sip_caller",
            "from",
        ),
    )
    safe_caller, cli_status = sanitize_caller_id(raw_caller)

    participant = _metadata_value(
        room,
        ("participant_identity", "participantIdentity", "identity"),
    )
    sip_call_id = _metadata_value(
        room,
        ("sip.callID", "sip.callId", "sip_call_id", "sipCallId", "Call-ID"),
    )
    provider_call_sid = _metadata_value(
        room,
        (
            "provider_call_sid",
            "providerCallSid",
            "call_sid",
            "callSid",
            "CallSid",
            "exotel_call_sid",
        ),
    )
    return CallTelephonyContext(
        external_call_sid=room_name,
        dialed_number=dialed_norm,
        caller_number=safe_caller,
        participant_identity=participant,
        livekit_room_name=room_name,
        sip_call_id=sip_call_id,
        provider_call_sid=provider_call_sid,
        raw_dialed_identity=raw_dialed,
        caller_id_status=cli_status,
    )


class TelephonyTransferAdapter:
    """Safe transfer boundary. No provider action occurs unless explicitly enabled."""

    def __init__(
        self,
        *,
        transfer_enabled: bool,
        reception_destination: str = "",
        emergency_destination: str = "",
    ) -> None:
        self.transfer_enabled = transfer_enabled
        self.reception_destination = reception_destination
        self.emergency_destination = emergency_destination

    async def request_transfer(
        self,
        *,
        emergency: bool = False,
    ) -> TransferResult:
        destination = (
            self.emergency_destination if emergency else self.reception_destination
        )
        if not self.transfer_enabled:
            return TransferResult(
                TransferOutcome.NOT_CONFIGURED,
                detail="Telephony transfer is disabled.",
            )
        if not destination:
            return TransferResult(
                TransferOutcome.NOT_CONFIGURED,
                detail="No configured transfer destination.",
            )
        return TransferResult(
            TransferOutcome.REQUESTED,
            destination=destination,
            detail="Transfer request adapter is ready; provider execution is not live.",
        )


def validate_livekit_sip_configuration(config: Any) -> list[str]:
    """Return actionable missing-configuration items without exposing credentials."""
    issues: list[str] = []
    if not getattr(config.livekit, "is_configured", False):
        issues.append("LiveKit URL/API credentials are missing.")
    if not getattr(config.livekit, "sip_trunk_id", ""):
        issues.append("LiveKit SIP trunk ID is missing.")
    if not getattr(config.livekit, "sip_dispatch_rule_id", ""):
        issues.append("LiveKit SIP dispatch rule ID is missing.")
    if not getattr(config, "telephony_enabled", False):
        issues.append("TELEPHONY_ENABLED is false.")
    if not getattr(config.livekit, "sip_inbound_enabled", False):
        issues.append("LIVEKIT_SIP_INBOUND_ENABLED is false.")
    if not getattr(config, "fallback_did_number", ""):
        issues.append("No inbound DID or fallback DID is configured.")
    if not getattr(config.backend, "is_configured", False):
        issues.append("Live backend URL/service JWT configuration is missing.")
    if getattr(config, "transfer_enabled", False):
        if not getattr(config, "reception_transfer_destination", ""):
            issues.append("Reception transfer destination is missing.")
        if not getattr(config, "emergency_transfer_destination", ""):
            issues.append("Emergency transfer destination is missing.")
    return issues


def validate_inbound_call_metadata(
    context: CallTelephonyContext,
) -> list[str]:
    """Validate required routing metadata; missing/withheld/bad caller ID never blocks calls."""
    issues: list[str] = []
    if not context.external_call_sid.strip():
        issues.append("External call SID is missing.")
    if not context.dialed_number:
        issues.append("Dialed DID or called-number metadata is missing.")
    elif not _is_valid_routing_number(context.dialed_number):
        issues.append("Dialed DID or SIP route metadata is invalid.")
    return issues


def _is_valid_routing_number(value: str) -> bool:
    value = value.strip()
    if re.fullmatch(r"\+[1-9]\d{7,14}", value):
        return True
    if re.fullmatch(r"\d{5,15}", value):
        return True
    return re.fullmatch(r"sips?:[^@\s]+@[^\s]+", value, re.IGNORECASE) is not None


def get_livekit_readiness_report(config: Any) -> dict[str, object]:
    """Return non-secret startup status fields for operational diagnostics."""
    livekit_configured = bool(getattr(config.livekit, "is_configured", False))
    telephony_enabled = bool(getattr(config, "telephony_enabled", False))
    sip_inbound_enabled = bool(getattr(config.livekit, "sip_inbound_enabled", False))
    sip_trunk_configured = bool(
        sip_inbound_enabled and getattr(config.livekit, "sip_trunk_id", "")
    )
    sip_dispatch_configured = bool(
        sip_inbound_enabled and getattr(config.livekit, "sip_dispatch_rule_id", "")
    )
    stt_provider = getattr(config.speech, "stt_provider", "mock")
    tts_provider = getattr(config.speech, "tts_provider", "mock")
    llm_provider = getattr(getattr(config, "llm", None), "provider", "auto")
    if llm_provider == "auto":
        llm_provider = "gemini" if getattr(config.gemini, "is_configured", False) else "mock"

    google_credentials_path = getattr(config.speech, "google_credentials_path", "")
    google_credentials_configured = bool(
        google_credentials_path and Path(google_credentials_path).is_file()
    )

    local_stt_ready = False
    if stt_provider == "faster_whisper" and importlib.util.find_spec("faster_whisper") is not None:
        try:
            from anvaya_voice.providers.stt import _resolve_cached_whisper_model

            _resolve_cached_whisper_model(getattr(config.speech, "local_stt_model", "tiny"))
            local_stt_ready = True
        except Exception:
            local_stt_ready = False

    tts_installed_languages: list[str] = []
    local_tts_ready = False
    if tts_provider == "windows_sapi" and os.name == "nt" and importlib.util.find_spec("pyttsx3") is not None:
        try:
            from anvaya_voice.providers.tts import WindowsSapiTTSProvider

            installed = WindowsSapiTTSProvider.inspect_installed_languages()
            tts_installed_languages = list(installed)
            requested_tts_lang = getattr(config.speech, "local_tts_language", "en")
            local_tts_ready = requested_tts_lang in installed
        except Exception:
            local_tts_ready = False
    elif (
        tts_provider == "edge_tts"
        and importlib.util.find_spec("edge_tts") is not None
        and importlib.util.find_spec("av") is not None
    ):
        tts_installed_languages = ["en", "hi", "kn"]

    local_llm_ready = False
    if llm_provider == "ollama":
        try:
            from anvaya_voice.providers.llm import validate_local_ollama_config

            validate_local_ollama_config(config.llm)
            local_llm_ready = True
        except Exception:
            local_llm_ready = False

    stt_configured = (
        (stt_provider == "deepgram" and bool(getattr(config.speech, "deepgram_api_key", "")))
        or (stt_provider == "google" and google_credentials_configured)
        or (stt_provider == "faster_whisper" and local_stt_ready)
    )
    tts_configured = (
        (tts_provider == "cartesia" and bool(getattr(config.speech, "cartesia_api_key", "")))
        or (
            tts_provider == "elevenlabs"
            and bool(getattr(config.speech, "elevenlabs_api_key", ""))
        )
        or (tts_provider == "google" and google_credentials_configured)
        or (
            tts_provider in {"azure", "azure_speech"}
            and bool(getattr(config.speech, "azure_speech_key", ""))
            and bool(getattr(config.speech, "azure_speech_region", ""))
        )
        or (tts_provider == "windows_sapi" and local_tts_ready)
        or (
            tts_provider == "edge_tts"
            and importlib.util.find_spec("edge_tts") is not None
            and importlib.util.find_spec("av") is not None
        )
    )
    llm_configured = (
        bool(getattr(config.gemini, "is_configured", False))
        if llm_provider == "gemini"
        else local_llm_ready
    )
    transfer_enabled = bool(getattr(config, "transfer_enabled", False))
    reception_destination_configured = bool(
        getattr(config, "reception_transfer_destination", "")
    )
    emergency_destination_configured = bool(
        getattr(config, "emergency_transfer_destination", "")
    )

    missing: list[str] = []
    if not telephony_enabled:
        missing.append("TELEPHONY_ENABLED=true")
    if not sip_inbound_enabled:
        missing.append("LIVEKIT_SIP_INBOUND_ENABLED=true")
    if not livekit_configured:
        missing.append("LiveKit credentials")
    if not sip_trunk_configured:
        missing.append("LiveKit SIP trunk")
    if not sip_dispatch_configured:
        missing.append("LiveKit SIP dispatch rule")
    if not stt_configured:
        missing.append("STT provider")
    if not tts_configured:
        missing.append("TTS provider")
    if not llm_configured:
        missing.append("LLM provider")
    if transfer_enabled and not reception_destination_configured:
        missing.append("Reception transfer destination")
    if transfer_enabled and not emergency_destination_configured:
        missing.append("Emergency transfer destination")

    local_runtime_ready = bool(stt_configured and tts_configured and llm_configured)
    pstn_ready = False
    missing.append("External PSTN/carrier verification")

    return {
        "telephony_enabled": telephony_enabled,
        "sip_inbound_enabled": sip_inbound_enabled,
        "livekit_configured": livekit_configured,
        "sip_trunk_configured": sip_trunk_configured,
        "sip_dispatch_configured": sip_dispatch_configured,
        "stt_provider": stt_provider,
        "stt_configured": stt_configured,
        "tts_provider": tts_provider,
        "tts_configured": tts_configured,
        "tts_installed_languages": tts_installed_languages,
        "llm_provider": llm_provider,
        "llm_configured": llm_configured,
        "local_runtime_ready": local_runtime_ready,
        "pstn_ready": pstn_ready,
        "transfer_enabled": transfer_enabled,
        "reception_destination_configured": reception_destination_configured,
        "emergency_destination_configured": emergency_destination_configured,
        "readiness_tiers": {
            "tier1_local_pipeline_ready": local_runtime_ready,
            "tier2_local_simulated_telephony_ready": True,
            "tier3_livekit_runtime_configured": livekit_configured,
            "tier4_sip_trunk_and_dispatch_configured": bool(
                telephony_enabled
                and sip_inbound_enabled
                and livekit_configured
                and sip_trunk_configured
                and sip_dispatch_configured
            ),
            "tier5_external_pstn_carrier_ready": False,
        },
        "missing_external_dependencies": missing,
    }
