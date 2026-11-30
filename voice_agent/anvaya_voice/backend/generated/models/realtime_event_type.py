from enum import StrEnum

class RealtimeEventType(StrEnum):
    APPOINTMENT_BOOKED = "appointment.booked"
    APPOINTMENT_CANCELLED = "appointment.cancelled"
    APPOINTMENT_RESCHEDULED = "appointment.rescheduled"
    CALL_ENDED = "call.ended"
    CALL_STARTED = "call.started"
    ESCALATION_CREATED = "escalation.created"
    ESCALATION_RESOLVED = "escalation.resolved"
    JOURNEY_TRANSITIONED = "journey.transitioned"
    QUEUE_UPDATED = "queue.updated"
    SAFETY_FLAGGED = "safety.flagged"

    def __str__(self) -> str:
        return str(self.value)
