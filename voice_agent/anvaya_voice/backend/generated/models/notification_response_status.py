from enum import StrEnum

class NotificationResponseStatus(StrEnum):
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    QUEUED = "QUEUED"
    SENT = "SENT"

    def __str__(self) -> str:
        return str(self.value)
