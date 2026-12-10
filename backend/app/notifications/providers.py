"""Provider-neutral patient messaging adapters (WhatsApp Cloud API, SMS, Email, Mock)."""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

import httpx

from app.common.enums import NotificationChannel, NotificationTemplateCode
from app.core.config import Settings


def mask_destination(channel: NotificationChannel, raw_destination: str | None) -> str | None:
    """Mask phone/email destination so notification logs never store raw contact PII."""
    if not raw_destination:
        return None
    val = raw_destination.strip()
    if channel == NotificationChannel.EMAIL or "@" in val:
        local, _, domain = val.partition("@")
        if not domain:
            return "***@***"
        prefix = local[:1] if local else "*"
        return f"{prefix}***@{domain}"
    if len(val) <= 4:
        return "****"
    return f"{val[:3]}{'*' * max(2, len(val) - 7)}{val[-4:]}"


def verify_hmac_signature(raw_body: bytes, signature_header: str | None, secret: str) -> bool:
    """Verify `X-Hub-Signature-256` (`sha256=<hex>`) or `X-Anvaya-Signature` webhook HMAC."""
    if not secret or not signature_header:
        return False
    provided = signature_header.strip()
    if provided.lower().startswith("sha256="):
        provided = provided[7:].strip()
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(provided.lower(), expected.lower())


@dataclass(slots=True)
class DeliveryResult:
    ok: bool
    provider_name: str
    provider_message_id: str | None = None
    error: str | None = None
    retryable: bool = False


class NotificationProviderPort(Protocol):
    """Backward-compatible single-method provider port used by legacy & test adapters."""

    provider_name: str

    async def deliver(
        self,
        *,
        channel: NotificationChannel,
        destination: str,
        template_code: str,
        template_variables: dict[str, str],
        language: str,
    ) -> tuple[bool, str | None]: ...


class MessagingProviderPort(Protocol):
    """Extended messaging provider port returning provider message IDs & retryability."""

    provider_name: str

    async def send_message(
        self,
        *,
        hospital_id: UUID,
        patient_id: UUID,
        destination: str | None,
        channel: NotificationChannel,
        template_code: NotificationTemplateCode,
        template_variables: dict[str, str],
        language: str,
    ) -> DeliveryResult: ...


class LegacyProviderAdapter:
    """Wraps a `NotificationProviderPort` (e.g., `_FlakyProvider`) into `MessagingProviderPort`."""

    def __init__(self, inner: NotificationProviderPort) -> None:
        self._inner = inner
        self.provider_name = getattr(inner, "provider_name", "custom")

    async def send_message(
        self,
        *,
        hospital_id: UUID,
        patient_id: UUID,
        destination: str | None,
        channel: NotificationChannel,
        template_code: NotificationTemplateCode,
        template_variables: dict[str, str],
        language: str,
    ) -> DeliveryResult:
        ok, err = await self._inner.deliver(
            channel=channel,
            destination=destination or "",
            template_code=template_code.value,
            template_variables=template_variables,
            language=language,
        )
        return DeliveryResult(
            ok=ok,
            provider_name=self.provider_name,
            provider_message_id=None if not ok else f"msg-{patient_id.hex[:8]}",
            error=err,
            retryable=not ok,
        )


class MockMessagingProvider:
    """Zero-budget mock messaging provider that never pretends external delivery without configuration."""

    provider_name = "mock"

    def __init__(self, *, succeed: bool = False) -> None:
        self.succeed = succeed

    async def send_message(
        self,
        *,
        hospital_id: UUID,
        patient_id: UUID,
        destination: str | None,
        channel: NotificationChannel,
        template_code: NotificationTemplateCode,
        template_variables: dict[str, str],
        language: str,
    ) -> DeliveryResult:
        if not self.succeed:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error="Mock provider: live SMS/WhatsApp/Email gateway is not enabled in local mode.",
                retryable=False,
            )
        return DeliveryResult(
            ok=True,
            provider_name=self.provider_name,
            provider_message_id=f"mock-{channel.value.lower()}-{patient_id.hex[:10]}",
        )


_WA_TEMPLATE_MAP: dict[NotificationTemplateCode, str] = {
    NotificationTemplateCode.APPOINTMENT_CONFIRMED: "anvaya_appointment_confirmed",
    NotificationTemplateCode.APPOINTMENT_RESCHEDULED: "anvaya_appointment_rescheduled",
    NotificationTemplateCode.APPOINTMENT_CANCELLED: "anvaya_appointment_cancelled",
    NotificationTemplateCode.PREP_REMINDER: "anvaya_prep_reminder",
    NotificationTemplateCode.ESCALATION_CALLBACK: "anvaya_escalation_callback",
    NotificationTemplateCode.QUEUE_ALERT: "anvaya_queue_alert",
}


class WhatsAppCloudApiProvider:
    """Official Meta WhatsApp Cloud API adapter (Graph API v21.0)."""

    provider_name = "whatsapp_cloud_api"

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport

    def is_configured(self) -> bool:
        return bool(
            self._settings.whatsapp_enabled
            and self._settings.whatsapp_phone_number_id.strip()
            and self._settings.whatsapp_access_token.strip()
        )

    async def send_message(
        self,
        *,
        hospital_id: UUID,
        patient_id: UUID,
        destination: str | None,
        channel: NotificationChannel,
        template_code: NotificationTemplateCode,
        template_variables: dict[str, str],
        language: str,
    ) -> DeliveryResult:
        if not self.is_configured():
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error="WhatsApp Cloud API credentials are not configured.",
                retryable=False,
            )
        if not destination:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error="Missing recipient phone number for WhatsApp dispatch.",
                retryable=False,
            )

        to_e164 = "".join(ch for ch in destination if ch.isdigit())
        lang_code = "en" if not language else language.split("-")[0].lower()
        params = [
            {"type": "text", "text": str(v)[:120]}
            for _, v in sorted(template_variables.items())
        ]
        components: list[dict[str, Any]] = []
        if params:
            components.append({"type": "body", "parameters": params})

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_e164,
            "type": "template",
            "template": {
                "name": _WA_TEMPLATE_MAP.get(template_code, template_code.value.lower()),
                "language": {"code": lang_code},
                "components": components,
            },
        }
        url = (
            f"https://graph.facebook.com/{self._settings.whatsapp_api_version}/"
            f"{self._settings.whatsapp_phone_number_id.strip()}/messages"
        )
        headers = {
            "Authorization": f"Bearer {self._settings.whatsapp_access_token.strip()}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=10.0, transport=self._transport) as client:
                resp = await client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error=f"WhatsApp transport error: {type(exc).__name__}",
                retryable=True,
            )

        if resp.status_code in {429, 500, 502, 503, 504}:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error=f"WhatsApp gateway transient HTTP {resp.status_code}",
                retryable=True,
            )
        if resp.status_code >= 400:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error=f"WhatsApp gateway rejected message (HTTP {resp.status_code})",
                retryable=False,
            )

        data = resp.json() if resp.content else {}
        messages = data.get("messages") or []
        msg_id = messages[0].get("id") if messages and isinstance(messages[0], dict) else None
        return DeliveryResult(
            ok=True,
            provider_name=self.provider_name,
            provider_message_id=str(msg_id) if msg_id else None,
        )


class SmsGatewayProvider:
    """Generic HTTP SMS gateway adapter."""

    provider_name = "sms_http_gateway"

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport

    def is_configured(self) -> bool:
        return bool(
            self._settings.sms_provider_mode != "mock"
            and self._settings.sms_api_url.strip()
            and self._settings.sms_api_key.strip()
        )

    async def send_message(
        self,
        *,
        hospital_id: UUID,
        patient_id: UUID,
        destination: str | None,
        channel: NotificationChannel,
        template_code: NotificationTemplateCode,
        template_variables: dict[str, str],
        language: str,
    ) -> DeliveryResult:
        if not self.is_configured():
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error="SMS gateway credentials are not configured.",
                retryable=False,
            )
        if not destination:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error="Missing recipient phone number for SMS dispatch.",
                retryable=False,
            )
        body = {
            "sender_id": self._settings.sms_sender_id,
            "to": destination,
            "template_code": template_code.value,
            "variables": template_variables,
            "language": language,
        }
        headers = {
            "Authorization": f"Bearer {self._settings.sms_api_key.strip()}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=10.0, transport=self._transport) as client:
                resp = await client.post(
                    self._settings.sms_api_url.strip(), json=body, headers=headers
                )
        except httpx.HTTPError as exc:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error=f"SMS transport error: {type(exc).__name__}",
                retryable=True,
            )

        if resp.status_code in {429, 500, 502, 503, 504}:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error=f"SMS gateway transient HTTP {resp.status_code}",
                retryable=True,
            )
        if resp.status_code >= 400:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error=f"SMS gateway HTTP {resp.status_code}",
                retryable=False,
            )
        data = resp.json() if resp.content else {}
        msg_id = data.get("message_id") or data.get("sid") or data.get("id")
        return DeliveryResult(
            ok=True,
            provider_name=self.provider_name,
            provider_message_id=str(msg_id) if msg_id else None,
        )


class EmailGatewayProvider:
    """HTTP email relay adapter."""

    provider_name = "email_http_relay"

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport

    def is_configured(self) -> bool:
        return bool(
            self._settings.email_provider_mode != "mock"
            and self._settings.email_api_url.strip()
            and self._settings.email_api_key.strip()
            and self._settings.email_from_address.strip()
        )

    async def send_message(
        self,
        *,
        hospital_id: UUID,
        patient_id: UUID,
        destination: str | None,
        channel: NotificationChannel,
        template_code: NotificationTemplateCode,
        template_variables: dict[str, str],
        language: str,
    ) -> DeliveryResult:
        if not self.is_configured():
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error="Email relay credentials are not configured.",
                retryable=False,
            )
        if not destination:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error="Missing recipient email address.",
                retryable=False,
            )
        body = {
            "from": self._settings.email_from_address.strip(),
            "to": destination,
            "template_code": template_code.value,
            "variables": template_variables,
            "language": language,
        }
        headers = {
            "Authorization": f"Bearer {self._settings.email_api_key.strip()}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=10.0, transport=self._transport) as client:
                resp = await client.post(
                    self._settings.email_api_url.strip(), json=body, headers=headers
                )
        except httpx.HTTPError as exc:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error=f"Email transport error: {type(exc).__name__}",
                retryable=True,
            )

        if resp.status_code in {429, 500, 502, 503, 504}:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error=f"Email relay transient HTTP {resp.status_code}",
                retryable=True,
            )
        if resp.status_code >= 400:
            return DeliveryResult(
                ok=False,
                provider_name=self.provider_name,
                error=f"Email relay HTTP {resp.status_code}",
                retryable=False,
            )
        data = resp.json() if resp.content else {}
        msg_id = data.get("message_id") or data.get("id")
        return DeliveryResult(
            ok=True,
            provider_name=self.provider_name,
            provider_message_id=str(msg_id) if msg_id else None,
        )


def resolve_messaging_provider(
    *,
    channel: NotificationChannel,
    settings: Settings,
    override_provider: NotificationProviderPort | MessagingProviderPort | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MessagingProviderPort:
    """Resolve active channel provider without pretending unconfigured gateways work."""
    if override_provider is not None:
        if hasattr(override_provider, "send_message"):
            return override_provider  # type: ignore[return-value]
        return LegacyProviderAdapter(override_provider)  # type: ignore[arg-type]

    if channel == NotificationChannel.WHATSAPP and settings.whatsapp_enabled:
        return WhatsAppCloudApiProvider(settings, transport=transport)
    if channel == NotificationChannel.SMS and settings.sms_provider_mode != "mock":
        return SmsGatewayProvider(settings, transport=transport)
    if channel == NotificationChannel.EMAIL and settings.email_provider_mode != "mock":
        return EmailGatewayProvider(settings, transport=transport)

    if settings.notification_provider_mode == "mock_succeed":
        return MockMessagingProvider(succeed=True)
    return MockMessagingProvider(succeed=False)


def build_messaging_readiness(settings: Settings) -> dict[str, Any]:
    """Build honest messaging readiness report distinguishing mock vs configured channels."""
    wa = WhatsAppCloudApiProvider(settings)
    sms = SmsGatewayProvider(settings)
    email = EmailGatewayProvider(settings)
    return {
        "notification_provider_mode": settings.notification_provider_mode,
        "event_triggers_enabled": settings.notification_event_triggers_enabled,
        "channels": {
            "WHATSAPP": {
                "enabled": settings.whatsapp_enabled,
                "configured": wa.is_configured(),
                "webhook_secret_configured": bool(settings.whatsapp_webhook_app_secret.strip()),
                "api_version": settings.whatsapp_api_version,
                "status": "configured" if wa.is_configured() else "mock_or_unconfigured",
            },
            "SMS": {
                "mode": settings.sms_provider_mode,
                "configured": sms.is_configured(),
                "status": "configured" if sms.is_configured() else "mock_or_unconfigured",
            },
            "EMAIL": {
                "mode": settings.email_provider_mode,
                "configured": email.is_configured(),
                "status": "configured" if email.is_configured() else "mock_or_unconfigured",
            },
        },
        "limitations": [
            "Official Meta WhatsApp Cloud API requires verified Business Account, Phone Number ID, access token, and approved templates.",
            "SMS/Email require configured provider URLs and credentials before live outbound delivery.",
        ],
    }
