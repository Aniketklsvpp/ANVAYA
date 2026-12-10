"""Export all SQLAlchemy models so Alembic metadata discovers every table."""

from app.database.base import Base
from app.models.appointment import (
    Appointment,
    AppointmentSlot,
    Department,
    Doctor,
    DoctorDepartment,
    DoctorSchedule,
)
from app.models.communication import (
    Notification,
    NotificationAttempt,
    NotificationWebhookEvent,
)
from app.models.events import RealtimeEventRecord
from app.models.journey import CallSession, JourneyEvent, PatientJourney
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.models.operations import BillingRecord, QueueRecord, ReportStatusRecord
from app.models.patient import (
    Patient,
    PatientIdentifier,
    VerificationChallenge,
    VerificationSession,
)
from app.models.reliability import AuditLog, IdempotencyRecord
from app.models.safety import EscalationRecord, SafetyEvaluation
from app.models.telephony import TelephonyEvent
from app.models.tenant import Branch, Hospital, InboundNumber, ServiceIdentity

__all__ = [
    "Appointment",
    "AppointmentSlot",
    "AuditLog",
    "Base",
    "BillingRecord",
    "Branch",
    "CallSession",
    "Department",
    "Doctor",
    "DoctorDepartment",
    "DoctorSchedule",
    "EscalationRecord",
    "Hospital",
    "IdempotencyRecord",
    "InboundNumber",
    "JourneyEvent",
    "KnowledgeChunk",
    "KnowledgeDocument",
    "Notification",
    "NotificationAttempt",
    "NotificationWebhookEvent",
    "Patient",
    "PatientIdentifier",
    "PatientJourney",
    "QueueRecord",
    "RealtimeEventRecord",
    "ReportStatusRecord",
    "SafetyEvaluation",
    "ServiceIdentity",
    "TelephonyEvent",
    "VerificationChallenge",
    "VerificationSession",
]
