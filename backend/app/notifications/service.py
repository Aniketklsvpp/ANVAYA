"""Durable notification dispatch, consent/opt-out enforcement, webhooks, retries, and event triggers."""

from __future__ import annotations

import hashlib
import logging
from datetime import timedelta
from typing import Any
from uuid import UUID

import httpx
from fastapi import status
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.common.enums import (
    ActorType,
    NotificationChannel,
    NotificationStatus,
    NotificationTemplateCode,
)
from app.common.webhook_security import verify_webhook_hmac
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.idempotency import IdempotencyService, compute_request_hash
from app.database.base import utcnow
from app.models.communication import (
    Notification,
    NotificationAttempt,
    NotificationWebhookEvent,
)
from app.models.patient import Patient
from app.notifications.providers import (
    MessagingProviderPort,
    MockMessagingProvider,
    NotificationProviderPort,
    mask_destination,
    resolve_messaging_provider,
)
from app.schemas.notifications import (
    NotificationDeliveryWebhookRequest,
    NotificationDeliveryWebhookResponse,
    NotificationListResponse,
    NotificationRequest,
    NotificationResponse,
)

logger = logging.getLogger("anvaya.notifications")


def _to_notification_response(notif: Notification) -> NotificationResponse:
    return NotificationResponse(
        notification_id=notif.id,
        hospital_id=notif.hospital_id,
        patient_id=notif.patient_id,
        channel=NotificationChannel(notif.channel),
        template_code=(
            NotificationTemplateCode(notif.template_code) if notif.template_code else None
        ),
        status=NotificationStatus(notif.status),
        provider_name=notif.provider_name,
        provider_message_id=notif.provider_message_id,
        destination_masked=notif.destination_masked,
        retry_count=notif.retry_count,
        last_error=notif.last_error,
        delivered_at=notif.delivered_at,
        trigger_event=notif.trigger_event,
        appointment_id=notif.appointment_id,
        created_at=notif.created_at,
    )


def _check_patient_consent_and_destination(
    patient: Patient,
    channel: NotificationChannel,
) -> str:
    if not patient.consent_recorded:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "CONSENT_REQUIRED",
            "Patient consent is required before sending outbound notifications.",
        )
    if patient.opted_out_at is not None:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_OPTED_OUT",
            "Patient has opted out of outbound notifications.",
        )
    # Enforce channel-level opt-in whenever communication preferences were captured/updated.
    if patient.consent_source is not None:
        allowed = {
            NotificationChannel.SMS: patient.sms_opt_in,
            NotificationChannel.WHATSAPP: patient.whatsapp_opt_in,
            NotificationChannel.EMAIL: patient.email_opt_in,
        }[channel]
        if not allowed:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "CHANNEL_OPTED_OUT",
                f"Patient has not opted in to {channel.value} notifications.",
            )

    if channel == NotificationChannel.EMAIL:
        if not patient.email:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "DESTINATION_UNAVAILABLE",
                "Patient has no email address on file.",
            )
        return patient.email
    return patient.phone_number


async def send_notification(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    payload: NotificationRequest,
    idempotency_key: str,
    actor_id: str,
    settings: Settings,
    provider: NotificationProviderPort | MessagingProviderPort | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[int, dict[str, Any]]:
    """Create durable notification record, check consent/opt-out, dispatch via active provider, and audit."""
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

    destination = _check_patient_consent_and_destination(patient, payload.channel)
    masked_dest = mask_destination(payload.channel, destination)

    active_provider = resolve_messaging_provider(
        channel=payload.channel,
        settings=settings,
        override_provider=provider,
        transport=transport,
    )

    notif = Notification(
        hospital_id=hospital_id,
        patient_id=payload.patient_id,
        call_id=payload.call_id,
        journey_id=payload.journey_id,
        channel=payload.channel.value,
        template_code=payload.template_code.value,
        template_variables=payload.template_variables,
        language=payload.language,
        status=NotificationStatus.DISPATCHED.value,
        provider_name=getattr(active_provider, "provider_name", "mock"),
        destination_masked=masked_dest,
        trigger_event=payload.trigger_event,
        appointment_id=payload.appointment_id,
    )
    db.add(notif)
    await db.flush()

    max_attempts = max(1, settings.notification_max_retries + 1)
    delivered = False
    last_error: str | None = None
    attempts_used = 0
    provider_msg_id: str | None = None

    for attempt_no in range(1, max_attempts + 1):
        attempts_used = attempt_no
        res = await active_provider.send_message(
            hospital_id=hospital_id,
            patient_id=payload.patient_id,
            destination=destination,
            channel=payload.channel,
            template_code=payload.template_code,
            template_variables=payload.template_variables,
            language=payload.language,
        )
        last_error = res.error
        provider_msg_id = res.provider_message_id or provider_msg_id
        db.add(
            NotificationAttempt(
                hospital_id=hospital_id,
                notification_id=notif.id,
                attempt_number=attempt_no,
                provider_name=res.provider_name,
                provider_status="SENT" if res.ok else "FAILED",
                error_message=res.error,
            )
        )
        if res.ok:
            delivered = True
            break
        if not res.retryable and attempt_no == 1 and isinstance(active_provider, MockMessagingProvider):
            # Preserve predictable failure retry attempts when legacy mock mode is active.
            continue

    notif.status = NotificationStatus.SENT.value if delivered else NotificationStatus.FAILED.value
    notif.provider_message_id = provider_msg_id
    notif.retry_count = max(0, attempts_used - 1)
    notif.last_error = None if delivered else last_error
    notif.next_retry_at = (
        None if delivered else utcnow() + timedelta(seconds=60 * max(1, notif.retry_count + 1))
    )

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
            "provider": notif.provider_name,
            "trigger_event": payload.trigger_event,
        },
    )

    resp_dict = _to_notification_response(notif).model_dump(mode="json")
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


async def list_notifications(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    patient_id: UUID | None = None,
    status_filter: NotificationStatus | None = None,
    limit: int = 50,
) -> NotificationListResponse:
    """List tenant-scoped notifications with delivery & retry metadata."""
    stmt = (
        select(Notification)
        .where(Notification.hospital_id == hospital_id)
        .order_by(desc(Notification.created_at))
        .limit(max(1, min(limit, 200)))
    )
    if patient_id is not None:
        stmt = stmt.where(Notification.patient_id == patient_id)
    if status_filter is not None:
        stmt = stmt.where(Notification.status == status_filter.value)

    rows = (await db.execute(stmt)).scalars().all()
    return NotificationListResponse(items=[_to_notification_response(r) for r in rows])


async def retry_notification(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    notification_id: UUID,
    actor_id: str,
    settings: Settings,
    provider: NotificationProviderPort | MessagingProviderPort | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> NotificationResponse:
    """Re-attempt delivery of a failed or retry-pending notification after re-checking consent."""
    notif = (
        await db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if notif is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Notification not found.")

    if notif.status in {NotificationStatus.DELIVERED.value, NotificationStatus.CANCELLED.value}:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "NOTIFICATION_FINALIZED",
            f"Notification in status {notif.status} cannot be retried.",
        )

    patient = (
        await db.execute(
            select(Patient).where(
                Patient.id == notif.patient_id,
                Patient.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient not found.")

    channel = NotificationChannel(notif.channel)
    destination = _check_patient_consent_and_destination(patient, channel)
    active_provider = resolve_messaging_provider(
        channel=channel,
        settings=settings,
        override_provider=provider,
        transport=transport,
    )

    attempt_no = notif.retry_count + 2
    res = await active_provider.send_message(
        hospital_id=hospital_id,
        patient_id=notif.patient_id,
        destination=destination,
        channel=channel,
        template_code=NotificationTemplateCode(notif.template_code),
        template_variables=notif.template_variables or {},
        language=notif.language,
    )
    notif.retry_count += 1
    notif.provider_name = res.provider_name
    notif.provider_message_id = res.provider_message_id or notif.provider_message_id
    if res.ok:
        notif.status = NotificationStatus.SENT.value
        notif.last_error = None
        notif.next_retry_at = None
    else:
        notif.status = (
            NotificationStatus.RETRY_PENDING.value
            if res.retryable and notif.retry_count < max(1, settings.notification_max_retries + 2)
            else NotificationStatus.FAILED.value
        )
        notif.last_error = res.error
        notif.next_retry_at = utcnow() + timedelta(seconds=60 * notif.retry_count)

    db.add(
        NotificationAttempt(
            hospital_id=hospital_id,
            notification_id=notif.id,
            attempt_number=attempt_no,
            provider_name=res.provider_name,
            provider_status=notif.status,
            error_message=res.error,
        )
    )
    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=notif.call_id,
        actor_type=ActorType.SUPERVISOR,
        actor_id=actor_id,
        action="NOTIFICATION_RETRIED",
        resource_type="notification",
        resource_id=str(notif.id),
        metadata={"status": notif.status, "retry_count": notif.retry_count},
    )
    await db.commit()
    await db.refresh(notif)
    return _to_notification_response(notif)


async def process_delivery_webhook(
    db: AsyncSession,
    *,
    raw_body: bytes,
    signature_header: str | None,
    payload: NotificationDeliveryWebhookRequest,
    settings: Settings,
) -> NotificationDeliveryWebhookResponse:
    """Verify signed delivery receipt webhook and transition SENT -> DELIVERED / FAILED."""
    secret = settings.whatsapp_webhook_app_secret.strip() or settings.telephony_webhook_secret.strip()
    verify_webhook_hmac(
        raw_body=raw_body,
        signature_header=signature_header,
        secret=secret,
        timestamp_epoch=payload.timestamp_epoch,
        replay_ttl_seconds=settings.telephony_replay_ttl_seconds,
    )

    if payload.status not in {NotificationStatus.DELIVERED, NotificationStatus.FAILED}:
        raise AppError(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_DELIVERY_STATUS",
            "Delivery callbacks may only report DELIVERED or FAILED.",
        )

    notif = (
        await db.execute(
            select(Notification).where(
                Notification.provider_message_id == payload.provider_message_id,
                Notification.provider_name == payload.provider_name,
            )
        )
    ).scalar_one_or_none()
    if notif is None:
        return NotificationDeliveryWebhookResponse(accepted=True, matched_notification_id=None)

    existing_event = (
        await db.execute(
            select(NotificationWebhookEvent).where(
                NotificationWebhookEvent.hospital_id == notif.hospital_id,
                NotificationWebhookEvent.provider_name == payload.provider_name,
                NotificationWebhookEvent.provider_event_id == payload.provider_event_id,
            )
        )
    ).scalar_one_or_none()
    if existing_event is not None:
        if existing_event.notification_id != notif.id:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "WEBHOOK_EVENT_CONFLICT",
                "Provider event ID is already associated with another notification.",
            )
        if existing_event.payload_sha256 != hashlib.sha256(raw_body).hexdigest():
            raise AppError(
                status.HTTP_409_CONFLICT,
                "WEBHOOK_EVENT_CONFLICT",
                "Provider event ID was replayed with different contents.",
            )
        return NotificationDeliveryWebhookResponse(
            accepted=True,
            matched_notification_id=notif.id,
            status=NotificationStatus(notif.status),
        )

    if notif.status != NotificationStatus.SENT.value:
        return NotificationDeliveryWebhookResponse(
            accepted=True,
            matched_notification_id=notif.id,
            status=NotificationStatus(notif.status),
        )

    notification_id = notif.id
    hospital_id = notif.hospital_id
    db.add(
        NotificationWebhookEvent(
            hospital_id=hospital_id,
            notification_id=notification_id,
            provider_name=payload.provider_name,
            provider_event_id=payload.provider_event_id,
            payload_sha256=hashlib.sha256(raw_body).hexdigest(),
        )
    )
    notif.status = payload.status.value
    if payload.status == NotificationStatus.DELIVERED:
        notif.delivered_at = payload.delivered_at or utcnow()
        notif.last_error = None
        notif.next_retry_at = None
    elif payload.status == NotificationStatus.FAILED:
        notif.last_error = payload.error_message or "Delivery failure reported via provider webhook."

    db.add(
        NotificationAttempt(
            hospital_id=notif.hospital_id,
            notification_id=notif.id,
            attempt_number=notif.retry_count + 1,
            provider_name=payload.provider_name,
            provider_status=payload.status.value,
            error_message=payload.error_message,
        )
    )
    record_audit_log(
        db,
        hospital_id=notif.hospital_id,
        call_id=notif.call_id,
        actor_type=ActorType.SYSTEM,
        actor_id="delivery-webhook",
        action="NOTIFICATION_DELIVERY_UPDATED",
        resource_type="notification",
        resource_id=str(notif.id),
        metadata={"status": notif.status, "provider_name": payload.provider_name},
    )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        committed_event = (
            await db.execute(
                select(NotificationWebhookEvent).where(
                    NotificationWebhookEvent.hospital_id == hospital_id,
                    NotificationWebhookEvent.provider_name == payload.provider_name,
                    NotificationWebhookEvent.provider_event_id == payload.provider_event_id,
                )
            )
        ).scalar_one_or_none()
        if committed_event is None or committed_event.notification_id != notification_id:
            raise
        current_notif = (
            await db.execute(select(Notification).where(Notification.id == notification_id))
        ).scalar_one()
        return NotificationDeliveryWebhookResponse(
            accepted=True,
            matched_notification_id=current_notif.id,
            status=NotificationStatus(current_notif.status),
        )
    return NotificationDeliveryWebhookResponse(
        accepted=True,
        matched_notification_id=notif.id,
        status=NotificationStatus(notif.status),
    )


async def trigger_appointment_notification(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    patient_id: UUID,
    appointment_id: UUID,
    call_id: UUID | None,
    journey_id: UUID | None,
    template_code: NotificationTemplateCode,
    template_variables: dict[str, str],
    trigger_event: str,
    settings: Settings,
) -> None:
    """Fire-and-forget post-commit appointment notification; failures never roll back appointments."""
    if not settings.notification_event_triggers_enabled:
        return
    try:
        patient = (
            await db.execute(
                select(Patient).where(
                    Patient.id == patient_id,
                    Patient.hospital_id == hospital_id,
                )
            )
        ).scalar_one_or_none()
        if patient is None or not patient.consent_recorded or patient.opted_out_at is not None:
            return

        channel: NotificationChannel | None = None
        if patient.preferred_channel:
            pref = NotificationChannel(patient.preferred_channel)
            if (
                (pref == NotificationChannel.SMS and patient.sms_opt_in)
                or (pref == NotificationChannel.WHATSAPP and patient.whatsapp_opt_in)
                or (pref == NotificationChannel.EMAIL and patient.email_opt_in and patient.email)
            ):
                channel = pref
        if channel is None:
            if patient.whatsapp_opt_in:
                channel = NotificationChannel.WHATSAPP
            elif patient.sms_opt_in:
                channel = NotificationChannel.SMS
            elif patient.email_opt_in and patient.email:
                channel = NotificationChannel.EMAIL

        if channel is None:
            return

        await send_notification(
            db,
            hospital_id=hospital_id,
            payload=NotificationRequest(
                patient_id=patient_id,
                call_id=call_id,
                journey_id=journey_id,
                appointment_id=appointment_id,
                trigger_event=trigger_event,
                channel=channel,
                template_code=template_code,
                template_variables=template_variables,
                language=patient.preferred_language or "en",
            ),
            idempotency_key=f"appt:{appointment_id}:{trigger_event}",
            actor_id="appointment-event-trigger",
            settings=settings,
        )
    except (SQLAlchemyError, AppError, httpx.HTTPError, RuntimeError, ValueError):
        logger.warning(
            "Non-fatal post-commit notification trigger failure for appointment=%s event=%s",
            appointment_id,
            trigger_event,
        )
        await db.rollback()
