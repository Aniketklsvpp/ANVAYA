"""Provider-neutral telephony, SIP dispatch, and transfer adapters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4

from app.common.enums import TransferDestinationType, TransferState
from app.core.config import Settings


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
    """Provider-neutral SIP / LiveKit / PBX telephony interface."""

    provider_name: str

    def evaluate_readiness(self) -> dict[str, bool | str]: ...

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


class LocalSimulatedTelephonyAdapter:
    """Deterministic simulated telephony provider for automated tests and offline development."""

    provider_name = "local_sim"

    def __init__(
        self,
        *,
        simulate_provider_unavailable: bool = False,
        simulate_dispatch_failure: bool = False,
        simulate_transfer_failure: bool = False,
        auto_confirm_transfer: bool = False,
    ) -> None:
        self.simulate_provider_unavailable = simulate_provider_unavailable
        self.simulate_dispatch_failure = simulate_dispatch_failure
        self.simulate_transfer_failure = simulate_transfer_failure
        self.auto_confirm_transfer = auto_confirm_transfer
        self.dispatched_calls: list[str] = []
        self.transfer_requests: list[tuple[str, str, str]] = []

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


class LiveKitSipTelephonyAdapter:
    """Report LiveKit configuration while refusing unimplemented provider actions."""

    provider_name = "livekit_sip"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def evaluate_readiness(self) -> dict[str, bool | str]:
        lk_configured = bool(
            self._settings.livekit_url.strip()
            and "example.livekit.cloud" not in self._settings.livekit_url
            and self._settings.livekit_api_key.strip()
            and self._settings.livekit_api_secret.strip()
        )
        trunk_ready = lk_configured and bool(self._settings.livekit_sip_trunk_id.strip())
        dispatch_ready = trunk_ready and bool(self._settings.livekit_sip_dispatch_rule_id.strip())
        return {
            "livekit_connectivity_ready": False,
            "sip_trunk_ready": trunk_ready,
            "inbound_dispatch_ready": dispatch_ready,
            "human_transfer_ready": False,
            "pstn_operational": False,
            "detail": (
                "LiveKit SIP credentials, trunk, and dispatch rule are configured; provider "
                "connectivity, dispatch, transfer, and carrier PSTN have not been verified."
                if dispatch_ready
                else "LiveKit SIP configuration is incomplete; provider connectivity and PSTN "
                "have not been verified."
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
        return TelephonyTransferDispatchResult(
            state=TransferState.TRANSFER_FAILED,
            failure_reason=(
                "LiveKit provider-side transfer is not implemented; no transfer request was sent."
            ),
        )


def build_telephony_adapter(settings: Settings) -> TelephonyProviderPort:
    if settings.telephony_provider.strip().lower() == "livekit_sip":
        return LiveKitSipTelephonyAdapter(settings)
    return LocalSimulatedTelephonyAdapter()
