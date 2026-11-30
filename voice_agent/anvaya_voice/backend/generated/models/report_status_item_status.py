from enum import StrEnum

class ReportStatusItemStatus(StrEnum):
    PROCESSING = "PROCESSING"
    READY_FOR_PICKUP = "READY_FOR_PICKUP"
    RELEASED_TO_PORTAL = "RELEASED_TO_PORTAL"
    SAMPLE_COLLECTED = "SAMPLE_COLLECTED"

    def __str__(self) -> str:
        return str(self.value)
