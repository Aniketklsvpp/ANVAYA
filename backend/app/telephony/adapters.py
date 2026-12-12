"""Provider-neutral telephony, SIP dispatch, capability matrix, and transfer adapters."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Protocol
from uuid import uuid4

from app.common.enums import TransferDestinationType, TransferState
from app.common.webhook_security import verify_webhook_hmac
from app.core.config import Settings

KNOWN_CLOUD_SIP_PROVIDERS = frozenset({"exotel", "ozonetel", "sip_trunk", "indian_cloud_sip"})


@dataclass(frozen=True)
class TelephonyCapabilities:
    """Explicit provider capability matrix; unsupported capabilities must stay False."""

    inbound_did: bool = False
    sip_connectivity: bool = False
    livekit_compatible: bool = False
    caller_id_preservation: bool = False
    sip_refer_transfer: bool = False
    api_based_transfer: bool = False
    webhooks: bool = False
    call_recording_controls: bool = False
    call_lifecycle_events: bool = False

    def as_dict(self) -> dict[str, bool]:
        return asdict(self)


@dataclass(frozen=True)
class TelephonyDispatchResult:
    dispatched: bool
    room_name: str | None = None
    provider_ref: str | None = None
    detail: str = ""


@dataclass(frozen=True)
class TelephonyTransferDispatchResult:
    state: TransferState
    provider_ref: str | None = None
    failure_reason: str | None = None


class TelephonyProviderPort(Protocol):
    """Provider-neutral SIP / LiveKit / Cloud-Telephony interface."""

    provider_name: str

    def capabilities(self) -> TelephonyCapabilities: ...

    def evaluate_readiness(self) -> dict[str, bool | str]: ...

    def verify_webhook_signature(
        self,
        *,
        raw_body: bytes,
        signature_header: str | None,
        secret: str,
        timestamp_epoch: int | None,
        replay_ttl_seconds: int,
    ) -> None: ...

    async def dispatch_inbound_call(
        self,
        *,
        external_call_sid: str,
        hospital_id: str,
        branch_id: str | None,
        dialed_number: str,
    ) -> TelephonyDispatchResult: ...

    async def initiate_transfer(
        self,
        *,
        external_call_sid: str,
        destination_type: TransferDestinationType,
        destination_target: str,
    ) -> TelephonyTransferDispatchResult: ...


class _BaseWebhookVerificationMixin:
    def verify_webhook_signature(
        self,
        *,
        raw_body: bytes,
        signature_header: str | None,
        secret: str,
        timestamp_epoch: int | None,
        replay_ttl_seconds: int,
    ) -> None:
        verify_webhook_hmac(
            raw_body=raw_body,
            signature_header=signature_header,
            secret=secret,
            timestamp_epoch=timestamp_epoch,
            replay_ttl_seconds=replay_ttl_seconds,
            require_timestamp=True,
        )


class NullTelephonyAdapter(_BaseWebhookVerificationMixin):
    """Explicit disabled (`TELEPHONY_PROVIDER=none`) adapter for non-telephony mode."""

    provider_name = "none"

    def capabilities(self) -> TelephonyCapabilities:
        return TelephonyCapabilities()

    def evaluate_readiness(self) -> dict[str, bool | str]:
        return {
            "livekit_connectivity_ready": False,
            "sip_trunk_ready": False,
            "inbound_dispatch_ready": False,
            "human_transfer_ready": False,
            "pstn_operational": False,
            "detail": "Telephony provider is disabled (TELEPHONY_PROVIDER=none or TELEPHONY_ENABLED=false).",
        }

    async def dispatch_inbound_call(
        self,
        *,
        external_call_sid: str,
        hospital_id: str,
        branch_id: str | None,
        dialed_number: str,
    ) -> TelephonyDispatchResult:
        return TelephonyDispatchResult(
            dispatched=False,
            detail="Telephony provider is disabled.",
        )

    async def initiate_transfer(
        self,
        *,
        external_call_sid: str,
        destination_type: TransferDestinationType,
        destination_target: str,
    ) -> TelephonyTransferDispatchResult:
        return TelephonyTransferDispatchResult(
            state=TransferState.TRANSFER_FAILED,
            failure_reason="Telephony provider is disabled.",
        )


class UnknownTelephonyAdapter(_BaseWebhookVerificationMixin):
    """Fail-closed adapter for unrecognized TELEPHONY_PROVIDER values."""

    def __init__(self, provider_name: str) -> None:
        self.provider_name = provider_name or "unknown"

    def capabilities(self) -> TelephonyCapabilities:
        return TelephonyCapabilities()

    def evaluate_readiness(self) -> dict[str, bool | str]:
        return {
            "livekit_connectivity_ready": False,
            "sip_trunk_ready": False,
            "inbound_dispatch_ready": False,
            "human_transfer_ready": False,
            "pstn_operational": False,
            "detail": f"Unknown or unsupported telephony provider '{self.provider_name}'.",
        }

    async def dispatch_inbound_call(
        self,
        *,
        external_call_sid: str,
        hospital_id: str,
        branch_id: str | None,
        dialed_number: str,
    ) -> TelephonyDispatchResult:
        return TelephonyDispatchResult(
            dispatched=False,
            detail=f"Unknown or unsupported telephony provider '{self.provider_name}'.",
        )

    async def initiate_transfer(
        self,
        *,
        external_call_sid: str,
        destination_type: TransferDestinationType,
        destination_target: str,
    ) -> TelephonyTransferDispatchResult:
        return TelephonyTransferDispatchResult(
            state=TransferState.TRANSFER_FAILED,
            failure_reason=f"Unknown or unsupported telephony provider '{self.provider_name}'.",
        )


class LocalSimulatedTelephonyAdapter(_BaseWebhookVerificationMixin):
    """Deterministic simulated telephony provider for automated tests and offline development."""

    provider_name = "local_sim"

    def __init__(
        self,
        *,
        simulate_provider_unavailable: bool = False,
        simulate_dispatch_failure: bool = False,
        simulate_transfer_failure: bool = False,
        auto_confirm_transfer: bool = False,
        capabilities_override: TelephonyCapabilities | None = None,
    ) -> None:
        self.simulate_provider_unavailable = simulate_provider_unavailable
        self.simulate_dispatch_failure = simulate_dispatch_failure
        self.simulate_transfer_failure = simulate_transfer_failure
        self.auto_confirm_transfer = auto_confirm_transfer
        self._capabilities_override = capabilities_override
        self.dispatched_calls: list[str] = []
        self.transfer_requests: list[tuple[str, str, str]] = []

    def capabilities(self) -> TelephonyCapabilities:
        if self._capabilities_override is not None:
            return self._capabilities_override
        return TelephonyCapabilities(
            inbound_did=True,
            sip_connectivity=False,
            livekit_compatible=False,
            caller_id_preservation=True,
            sip_refer_transfer=False,
            api_based_transfer=not self.simulate_provider_unavailable,
            webhooks=True,
            call_recording_controls=False,
            call_lifecycle_events=True,
        )

    def evaluate_readiness(self) -> dict[str, bool | str]:
        return {
            "livekit_connectivity_ready": False,
            "sip_trunk_ready": False,
            "inbound_dispatch_ready": not self.simulate_provider_unavailable,
            "human_transfer_ready": False,
            "pstn_operational": False,
            "detail": (
                "Simulated local telephony adapter active; no live LiveKit Cloud or carrier SIP trunk configured."
            ),
        }

    async def dispatch_inbound_call(
        self,
        *,
        external_call_sid: str,
        hospital_id: str,
        branch_id: str | None,
        dialed_number: str,
    ) -> TelephonyDispatchResult:
        if self.simulate_provider_unavailable or self.simulate_dispatch_failure:
            return TelephonyDispatchResult(
                dispatched=False,
                detail="Simulated telephony provider unavailable or dispatch rejected.",
            )
        self.dispatched_calls.append(external_call_sid)
        return TelephonyDispatchResult(
            dispatched=True,
            room_name=f"anvaya-call-{external_call_sid}",
            provider_ref=f"sim-disp-{uuid4().hex[:10]}",
            detail="Dispatched via simulated telephony adapter.",
        )

    async def initiate_transfer(
        self,
        *,
        external_call_sid: str,
        destination_type: TransferDestinationType,
        destination_target: str,
    ) -> TelephonyTransferDispatchResult:
        if (
            self.simulate_provider_unavailable
            or self.simulate_transfer_failure
            or not destination_target
            or destination_target == "UNCONFIGURED"
        ):
            return TelephonyTransferDispatchResult(
                state=TransferState.TRANSFER_FAILED,
                failure_reason=(
                    "No human transfer destination number or SIP route is configured."
                    if not destination_target or destination_target == "UNCONFIGURED"
                    else "Simulated telephony provider transfer unavailable."
                ),
            )
        ref = f"sim-xfer-{uuid4().hex[:10]}"
        self.transfer_requests.append((external_call_sid, destination_type.value, destination_target))
        if self.auto_confirm_transfer:
            return TelephonyTransferDispatchResult(
                state=TransferState.TRANSFER_COMPLETED,
                provider_ref=ref,
            )
        return TelephonyTransferDispatchResult(
            state=TransferState.TRANSFER_REQUESTED,
            provider_ref=ref,
        )


class CloudSipTelephonyAdapter(_BaseWebhookVerificationMixin):
    """Provider-neutral adapter for Indian cloud telephony SIP providers (Exotel, Ozonetel, etc.)."""

    def __init__(self, provider_name: str, settings: Settings) -> None:
        self.provider_name = provider_name
        self._settings = settings

    def _has_did(self) -> bool:
        return bool(
            self._settings.telephony_did.strip() or self._settings.telephony_fallback_did.strip()
        )

    def _has_livekit_sip(self) -> bool:
        return bool(
            self._settings.telephony_enabled
            and self._settings.livekit_sip_inbound_enabled
            and self._settings.livekit_url.strip()
            and "example.livekit.cloud" not in self._settings.livekit_url
            and self._settings.livekit_sip_trunk_id.strip()
            and self._settings.livekit_sip_dispatch_rule_id.strip()
        )

    def capabilities(self) -> TelephonyCapabilities:
        if not self._settings.telephony_enabled:
            return TelephonyCapabilities()
        has_webhooks = bool(self._settings.telephony_webhook_secret.strip())
        return TelephonyCapabilities(
            inbound_did=self._has_did(),
            sip_connectivity=bool(self._settings.telephony_sip_uri.strip()),
            livekit_compatible=self._has_livekit_sip(),
            caller_id_preservation=False,  # Remains False until confirmed on live forwarded carrier call
            sip_refer_transfer=False,
            api_based_transfer=False,
            webhooks=has_webhooks,
            call_recording_controls=False,
            call_lifecycle_events=has_webhooks,
        )

    def evaluate_readiness(self) -> dict[str, bool | str]:
        if not self._settings.telephony_enabled:
            return {
                "livekit_connectivity_ready": False,
                "sip_trunk_ready": False,
                "inbound_dispatch_ready": False,
                "human_transfer_ready": False,
                "pstn_operational": False,
                "detail": (
                    f"Cloud SIP provider '{self.provider_name}' is disabled (TELEPHONY_ENABLED=false)."
                ),
            }
        caps = self.capabilities()
        configured = bool(
            caps.inbound_did
            and caps.sip_connectivity
            and caps.webhooks
            and self._settings.livekit_sip_inbound_enabled
        )
        # Configuration alone never asserts live SIP/PSTN connectivity
        return {
            "livekit_connectivity_ready": False,
            "sip_trunk_ready": False,
            "inbound_dispatch_ready": False,
            "human_transfer_ready": False,
            "pstn_operational": False,
            "detail": (
                f"Cloud SIP provider '{self.provider_name}' placeholders configured; live carrier "
                "SIP termination, CLI preservation, and transfer remain unverified."
                if configured
                else f"Cloud SIP provider '{self.provider_name}' configuration is incomplete or LIVEKIT_SIP_INBOUND_ENABLED=false."
            ),
        }

    async def dispatch_inbound_call(
        self,
        *,
        external_call_sid: str,
        hospital_id: str,
        branch_id: str | None,
        dialed_number: str,
    ) -> TelephonyDispatchResult:
        if not self._settings.telephony_enabled:
            return TelephonyDispatchResult(
                dispatched=False,
                detail=f"Provider '{self.provider_name}' is disabled (TELEPHONY_ENABLED=false).",
            )
        return TelephonyDispatchResult(
            dispatched=False,
            detail=(
                f"Provider '{self.provider_name}' live dispatch connector is disabled or unimplemented; "
                "use LiveKit SIP ingress room dispatch once trunk capabilities are verified."
            ),
        )

    async def initiate_transfer(
        self,
        *,
        external_call_sid: str,
        destination_type: TransferDestinationType,
        destination_target: str,
    ) -> TelephonyTransferDispatchResult:
        if not self._settings.telephony_enabled:
            return TelephonyTransferDispatchResult(
                state=TransferState.TRANSFER_FAILED,
                failure_reason=f"Provider '{self.provider_name}' is disabled (TELEPHONY_ENABLED=false).",
            )
        return TelephonyTransferDispatchResult(
            state=TransferState.TRANSFER_FAILED,
            failure_reason=(
                f"Provider '{self.provider_name}' call transfer execution is not implemented or unverified."
            ),
        )


class LiveKitSipTelephonyAdapter(_BaseWebhookVerificationMixin):
    """Report LiveKit SIP status honestly without equating env strings with live connectivity."""

    provider_name = "livekit_sip"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def capabilities(self) -> TelephonyCapabilities:
        if not self._settings.telephony_enabled:
            return TelephonyCapabilities()
        lk_configured = bool(
            self._settings.livekit_url.strip()
            and "example.livekit.cloud" not in self._settings.livekit_url
            and self._settings.livekit_api_key.strip()
            and self._settings.livekit_api_secret.strip()
        )
        dispatch_ready = (
            lk_configured
            and self._settings.livekit_sip_inbound_enabled
            and bool(self._settings.livekit_sip_trunk_id.strip())
            and bool(self._settings.livekit_sip_dispatch_rule_id.strip())
        )
        return TelephonyCapabilities(
            inbound_did=bool(
                self._settings.telephony_did.strip() or self._settings.telephony_fallback_did.strip()
            ),
            sip_connectivity=dispatch_ready,
            livekit_compatible=dispatch_ready,
            caller_id_preservation=False,
            sip_refer_transfer=False,
            api_based_transfer=False,
            webhooks=bool(self._settings.telephony_webhook_secret.strip()),
            call_recording_controls=False,
            call_lifecycle_events=bool(self._settings.telephony_webhook_secret.strip()),
        )

    def evaluate_readiness(self) -> dict[str, bool | str]:
        if not self._settings.telephony_enabled:
            return {
                "livekit_connectivity_ready": False,
                "sip_trunk_ready": False,
                "inbound_dispatch_ready": False,
                "human_transfer_ready": False,
                "pstn_operational": False,
                "detail": "LiveKit SIP telephony is disabled (TELEPHONY_ENABLED=false).",
            }
        if not self._settings.livekit_sip_inbound_enabled:
            return {
                "livekit_connectivity_ready": False,
                "sip_trunk_ready": False,
                "inbound_dispatch_ready": False,
                "human_transfer_ready": False,
                "pstn_operational": False,
                "detail": "LiveKit SIP inbound is disabled (LIVEKIT_SIP_INBOUND_ENABLED=false).",
            }
        caps = self.capabilities()
        configured = caps.livekit_compatible
        return {
            "livekit_connectivity_ready": False,
            "sip_trunk_ready": False,
            "inbound_dispatch_ready": False,
            "human_transfer_ready": False,
            "pstn_operational": False,
            "detail": (
                "LiveKit SIP credentials, trunk, and dispatch rule are configured; live provider "
                "connectivity, dispatch, transfer, and carrier PSTN have not been verified."
                if configured
                else "LiveKit SIP configuration is incomplete; provider connectivity and PSTN have not been verified."
            ),
        }

    async def dispatch_inbound_call(
        self,
        *,
        external_call_sid: str,
        hospital_id: str,
        branch_id: str | None,
        dialed_number: str,
    ) -> TelephonyDispatchResult:
        if not self._settings.telephony_enabled or not self._settings.livekit_sip_inbound_enabled:
            return TelephonyDispatchResult(
                dispatched=False,
                detail="LiveKit SIP inbound dispatch is disabled by configuration.",
            )
        return TelephonyDispatchResult(
            dispatched=False,
            detail=(
                "LiveKit provider-side dispatch is not implemented; configuration alone does "
                "not confirm an inbound call dispatch."
            ),
        )

    async def initiate_transfer(
        self,
        *,
        external_call_sid: str,
        destination_type: TransferDestinationType,
        destination_target: str,
    ) -> TelephonyTransferDispatchResult:
        if not self._settings.telephony_enabled:
            return TelephonyTransferDispatchResult(
                state=TransferState.TRANSFER_FAILED,
                failure_reason="LiveKit SIP telephony is disabled (TELEPHONY_ENABLED=false).",
            )
        return TelephonyTransferDispatchResult(
            state=TransferState.TRANSFER_FAILED,
            failure_reason=(
                "LiveKit provider-side transfer is not implemented; no transfer request was sent."
            ),
        )


def build_telephony_adapter(settings: Settings) -> TelephonyProviderPort:
    provider = settings.telephony_provider.strip().lower()
    is_prod = settings.app_env.strip().casefold() in {"prod", "production"}
    if provider in {"", "none", "disabled"}:
        return NullTelephonyAdapter()
    if provider == "local_sim":
        if is_prod:
            return NullTelephonyAdapter()
        return LocalSimulatedTelephonyAdapter()
    if provider == "livekit_sip":
        return LiveKitSipTelephonyAdapter(settings)
    if provider in KNOWN_CLOUD_SIP_PROVIDERS:
        return CloudSipTelephonyAdapter(provider, settings)
    return UnknownTelephonyAdapter(provider)
