from enum import StrEnum

class EndCallRequestEndReason(StrEnum):
    CALLER_HANGUP = "CALLER_HANGUP"
    CALL_DROPPED = "CALL_DROPPED"
    COMPLETED = "COMPLETED"
    SYSTEM_TIMEOUT = "SYSTEM_TIMEOUT"
    TRANSFERRED_TO_HUMAN = "TRANSFERRED_TO_HUMAN"

    def __str__(self) -> str:
        return str(self.value)
