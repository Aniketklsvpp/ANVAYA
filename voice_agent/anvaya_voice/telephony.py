"""Provider-independent telephony metadata and transfer interfaces."""

from __future__ import annotations

import importlib.util
import os
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any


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


def resolve_call_telephony_context(
    *,
    room_name: str,
    job_context: Any,
    fallback_did_number: str = "",
) -> CallTelephonyContext:
    room = getattr(job_context, "room", None)
    dialed = _metadata_value(
        room,
        (
            "dialed_number",
            "dialedNumber",
            "did_number",
            "sip_to",
            "sip.toAddress",
            "sip_toAddress",
        ),
    )
    caller = _metadata_value(
        room,
        (
            "caller_number",
            "callerNumber",
            "caller_id",
            "sip_from",
            "sip.fromAddress",
            "sip_caller",
        ),
    )
    participant = _metadata_value(
        room,
        ("participant_identity", "participantIdentity", "identity"),
    )
    return CallTelephonyContext(
        external_call_sid=room_name,
        dialed_number=dialed or fallback_did_number or None,
        caller_number=caller,
        participant_identity=participant,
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
        # Provider-specific SIP transfer is intentionally outside this package
        # until a hospital PBX/SIP route is supplied.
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
    if not getattr(config.livekit, "sip_ingress_configured", False):
        issues.append("LiveKit SIP trunk ID is missing.")
    if not getattr(config.livekit, "sip_dispatch_configured", False):
        issues.append("LiveKit SIP dispatch rule ID is missing.")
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
    """Validate routing metadata without using caller ID as patient identity."""
    issues: list[str] = []
    if not context.external_call_sid.strip():
        issues.append("External call SID is missing.")
    if not context.dialed_number:
        issues.append("Dialed DID or called-number metadata is missing.")
    elif not _is_valid_routing_number(context.dialed_number):
        issues.append("Dialed DID or SIP route metadata is invalid.")
    if context.caller_number and not _is_valid_caller_identifier(
        context.caller_number
    ):
        issues.append("Caller ID metadata format is invalid.")
    return issues


def _is_valid_routing_number(value: str) -> bool:
    value = value.strip()
    if re.fullmatch(r"\+[1-9]\d{7,14}", value):
        return True
    if re.fullmatch(r"\d{5,15}", value):
        return True
    return re.fullmatch(r"sip:[^@\s]+@[^\s]+", value, re.IGNORECASE) is not None


def _is_valid_caller_identifier(value: str) -> bool:
    value = value.strip()
    if value.casefold() in {"anonymous", "unknown", "restricted"}:
        return True
    return _is_valid_routing_number(value)


def get_livekit_readiness_report(config: Any) -> dict[str, object]:
    """Return non-secret startup status fields for operational diagnostics."""
    livekit_configured = bool(getattr(config.livekit, "is_configured", False))
    sip_trunk_configured = bool(
        getattr(config.livekit, "sip_ingress_configured", False)
    )
    sip_dispatch_configured = bool(
        getattr(config.livekit, "sip_dispatch_configured", False)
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
            import pyttsx3

            from anvaya_voice.providers.tts import _sapi_voice_languages

            engine = pyttsx3.init(driverName="sapi5")
            try:
                voices = engine.getProperty("voices") or []
                seen: set[str] = set()
                for voice in voices:
                    for code in _sapi_voice_languages(voice):
                        if code not in seen:
                            seen.add(code)
                            tts_installed_languages.append(code)
            finally:
                engine.stop()
            requested_tts_lang = getattr(config.speech, "local_tts_language", "en")
            local_tts_ready = requested_tts_lang in seen
        except Exception:
            local_tts_ready = False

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
        or (tts_provider == "windows_sapi" and local_tts_ready)
    )
    llm_configured = bool(getattr(config.gemini, "is_configured", False)) if llm_provider == "gemini" else local_llm_ready
    transfer_enabled = bool(getattr(config, "transfer_enabled", False))
    reception_destination_configured = bool(
        getattr(config, "reception_transfer_destination", "")
    )
    emergency_destination_configured = bool(
        getattr(config, "emergency_transfer_destination", "")
    )

    missing: list[str] = []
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
                livekit_configured and sip_trunk_configured and sip_dispatch_configured
            ),
            "tier5_external_pstn_carrier_ready": False,
        },
        "missing_external_dependencies": missing,
    }
