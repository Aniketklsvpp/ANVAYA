from enum import StrEnum

class ResolveEscalationRequestAction(StrEnum):
    CLAIM = "CLAIM"
    CLOSE = "CLOSE"
    RESOLVE = "RESOLVE"

    def __str__(self) -> str:
        return str(self.value)
