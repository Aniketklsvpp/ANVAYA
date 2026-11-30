"""Notification schemas matching contracts/openapi.yaml."""

from datetime import datetime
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
    channel: NotificationChannel
    template_code: NotificationTemplateCode
    template_variables: dict[str, str] = Field(default_factory=dict)
    language: str = Field(default="en", max_length=16)


class NotificationResponse(BaseModel):
    notification_id: UUID
    hospital_id: UUID
    patient_id: UUID
    channel: NotificationChannel
    status: NotificationStatus
    created_at: datetime
