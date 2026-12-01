from enum import StrEnum

class EscalationStatus(StrEnum):
    CLAIMED = "CLAIMED"
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"

    def __str__(self) -> str:
        return str(self.value)
