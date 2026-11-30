from enum import StrEnum

class ListPatientAppointmentsStatus(StrEnum):
    CANCELLED = "CANCELLED"
    CHECKED_IN = "CHECKED_IN"
    COMPLETED = "COMPLETED"
    CONFIRMED = "CONFIRMED"
    RESCHEDULED = "RESCHEDULED"

    def __str__(self) -> str:
        return str(self.value)
