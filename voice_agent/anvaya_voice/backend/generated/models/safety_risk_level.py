from enum import StrEnum

class SafetyRiskLevel(StrEnum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    LOW = "LOW"
    MODERATE = "MODERATE"
    NONE = "NONE"

    def __str__(self) -> str:
        return str(self.value)
