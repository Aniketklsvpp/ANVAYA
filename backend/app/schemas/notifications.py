"""Notification schemas matching contracts/openapi.yaml."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.common.enums import (
    NotificationChannel,
    NotificationStatus,
    NotificationTemplateCode,
)


class NotificationRequest(BaseModel):
    patient_id: UUID
    call_id: UUID | None = None
    journey_id: UUID | None = None
    appointment_id: UUID | None = None
    trigger_event: str | None = Field(default=None, max_length=64)
    channel: NotificationChannel
    template_code: NotificationTemplateCode
    template_variables: dict[str, str] = Field(default_factory=dict)
    language: str = Field(default="en", max_length=16)


class NotificationResponse(BaseModel):
    notification_id: UUID
    hospital_id: UUID
    patient_id: UUID
    channel: NotificationChannel
    template_code: NotificationTemplateCode | None = None
    status: NotificationStatus
    provider_name: str | None = None
    provider_message_id: str | None = None
    destination_masked: str | None = None
    retry_count: int = 0
    last_error: str | None = None
    delivered_at: datetime | None = None
    trigger_event: str | None = None
    appointment_id: UUID | None = None
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]


class NotificationDeliveryWebhookRequest(BaseModel):
    provider_name: str = Field(..., min_length=2, max_length=64)
    provider_message_id: str = Field(..., min_length=1, max_length=160)
    provider_event_id: str = Field(..., min_length=3, max_length=160)
    timestamp_epoch: int = Field(..., gt=0)
    status: Literal[NotificationStatus.DELIVERED, NotificationStatus.FAILED]
    error_message: str | None = Field(default=None, max_length=500)
    delivered_at: datetime | None = None


class NotificationDeliveryWebhookResponse(BaseModel):
    accepted: bool
    matched_notification_id: UUID | None = None
    status: NotificationStatus | None = None


class NotificationReadinessResponse(BaseModel):
    notification_provider_mode: str
    event_triggers_enabled: bool
    channels: dict[str, Any]
    limitations: list[str]
