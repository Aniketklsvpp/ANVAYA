from enum import StrEnum

class SafetyEvaluateResponseEvaluatedBy(StrEnum):
    DETERMINISTIC_RULES_ENGINE = "DETERMINISTIC_RULES_ENGINE"

    def __str__(self) -> str:
        return str(self.value)
