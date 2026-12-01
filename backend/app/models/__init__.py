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
from app.models.communication import Notification, NotificationAttempt
from app.models.events import RealtimeEventRecord
from app.models.journey import CallSession, JourneyEvent, PatientJourney
from app.models.knowledge import KnowledgeDocument
from app.models.operations import BillingRecord, QueueRecord, ReportStatusRecord
from app.models.patient import (
    Patient,
    PatientIdentifier,
    VerificationChallenge,
    VerificationSession,
)
from app.models.reliability import AuditLog, IdempotencyRecord
from app.models.safety import EscalationRecord, SafetyEvaluation
from app.models.tenant import Branch, Hospital, InboundNumber, ServiceIdentity

__all__ = [
    "Base",
    "Hospital",
    "Branch",
    "InboundNumber",
    "ServiceIdentity",
    "Patient",
    "PatientIdentifier",
    "VerificationChallenge",
    "VerificationSession",
    "PatientJourney",
    "CallSession",
    "JourneyEvent",
    "Department",
    "Doctor",
    "DoctorDepartment",
    "DoctorSchedule",
    "AppointmentSlot",
    "Appointment",
    "SafetyEvaluation",
    "EscalationRecord",
    "Notification",
    "NotificationAttempt",
    "RealtimeEventRecord",
    "IdempotencyRecord",
    "AuditLog",
    "KnowledgeDocument",
    "QueueRecord",
    "BillingRecord",
    "ReportStatusRecord",
]
