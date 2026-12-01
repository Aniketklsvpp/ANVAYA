from enum import StrEnum

class ResolveEscalationRequestResumeJourneyState(StrEnum):
    APPOINTMENT_SELECTION = "APPOINTMENT_SELECTION"
    COMPLETED = "COMPLETED"
    IN_HOSPITAL_COORDINATION = "IN_HOSPITAL_COORDINATION"
    VERIFIED = "VERIFIED"

    def __str__(self) -> str:
        return str(self.value)
