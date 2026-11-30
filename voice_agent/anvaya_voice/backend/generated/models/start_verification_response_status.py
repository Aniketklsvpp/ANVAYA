from enum import StrEnum

class StartVerificationResponseStatus(StrEnum):
    AWAITING_INPUT = "AWAITING_INPUT"
    CHALLENGE_SENT = "CHALLENGE_SENT"

    def __str__(self) -> str:
        return str(self.value)
