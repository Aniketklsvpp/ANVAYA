from enum import StrEnum

class CallStatus(StrEnum):
    ACTIVE = "ACTIVE"
    DROPPED = "DROPPED"
    ENDED = "ENDED"
    TRANSFERRED = "TRANSFERRED"

    def __str__(self) -> str:
        return str(self.value)
