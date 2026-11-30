"""Durable notification dispatch service with attempt history, retries, and mock provider abstraction."""

from typing import Protocol
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.common.enums import ActorType, NotificationChannel, NotificationStatus
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.idempotency import IdempotencyService, compute_request_hash
from app.models.communication import Notification, NotificationAttempt
from app.models.patient import Patient
from app.schemas.notifications import NotificationRequest, NotificationResponse


class NotificationProviderPort(Protocol):
    """Provider abstraction for SMS / WhatsApp / Email gateways."""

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


class MockNotificationProvider:
    """Development mock provider (never claims live external SMS/WhatsApp/Email delivery)."""

    provider_name = "mock"

    async def deliver(
        self,
        *,
        channel: NotificationChannel,
        destination: str,
        template_code: str,
        template_variables: dict[str, str],
        language: str,
    ) -> tuple[bool, str | None]:
        return True, None


async def send_notification(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    payload: NotificationRequest,
    idempotency_key: str,
    actor_id: str,
    settings: Settings,
    provider: NotificationProviderPort | None = None,
) -> tuple[int, dict]:
    """Create durable notification record, attempt delivery with retry tracking, and audit."""
    req_hash = compute_request_hash(payload.model_dump(mode="json"))
    existing = await IdempotencyService.get_existing(
        db,
        hospital_id=hospital_id,
        endpoint_key="POST:/notifications",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )
    if existing:
        return existing

    patient = (
        await db.execute(
            select(Patient).where(
                Patient.id == payload.patient_id,
                Patient.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient not found.")

    if not patient.consent_recorded:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "CONSENT_REQUIRED",
            "Patient consent is required before sending outbound notifications.",
        )

    if payload.channel == NotificationChannel.EMAIL:
        if not patient.email:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "DESTINATION_UNAVAILABLE",
                "Patient has no email address on file.",
            )
        destination = patient.email
    else:
        destination = patient.phone_number

    notif = Notification(
        hospital_id=hospital_id,
        patient_id=payload.patient_id,
        call_id=payload.call_id,
        journey_id=payload.journey_id,
        channel=payload.channel.value,
        template_code=payload.template_code.value,
        template_variables=payload.template_variables,
        language=payload.language,
        status=NotificationStatus.QUEUED.value,
    )
    db.add(notif)
    await db.flush()

    active_provider = provider or MockNotificationProvider()
    max_attempts = max(1, settings.notification_max_retries + 1)
    delivered = False

    for attempt_no in range(1, max_attempts + 1):
        ok, err_msg = await active_provider.deliver(
            channel=payload.channel,
            destination=destination,
            template_code=payload.template_code.value,
            template_variables=payload.template_variables,
            language=payload.language,
        )
        db.add(
            NotificationAttempt(
                hospital_id=hospital_id,
                notification_id=notif.id,
                attempt_number=attempt_no,
                provider_name=getattr(active_provider, "provider_name", "mock"),
                provider_status="SENT" if ok else "FAILED",
                error_message=err_msg,
            )
        )
        if ok:
            delivered = True
            break

    notif.status = NotificationStatus.SENT.value if delivered else NotificationStatus.FAILED.value

    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=payload.call_id,
        actor_type=ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="NOTIFICATION_SENT" if delivered else "NOTIFICATION_FAILED",
        resource_type="notification",
        resource_id=str(notif.id),
        metadata={
            "channel": payload.channel.value,
            "template_code": payload.template_code.value,
            "status": notif.status,
            "provider": getattr(active_provider, "provider_name", "mock"),
        },
    )

    resp_dict = NotificationResponse(
        notification_id=notif.id,
        hospital_id=notif.hospital_id,
        patient_id=notif.patient_id,
        channel=payload.channel,
        status=NotificationStatus(notif.status),
        created_at=notif.created_at,
    ).model_dump(mode="json")

    IdempotencyService.store(
        db,
        hospital_id=hospital_id,
        endpoint_key="POST:/notifications",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=status.HTTP_202_ACCEPTED,
        response_body=resp_dict,
    )
    await db.commit()
    return status.HTTP_202_ACCEPTED, resp_dict
