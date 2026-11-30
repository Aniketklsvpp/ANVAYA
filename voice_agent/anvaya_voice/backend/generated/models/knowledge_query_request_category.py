from enum import StrEnum

class KnowledgeQueryRequestCategory(StrEnum):
    BILLING_POLICY = "BILLING_POLICY"
    DIRECTIONS = "DIRECTIONS"
    GENERAL = "GENERAL"
    INSURANCE = "INSURANCE"
    PREPARATION = "PREPARATION"
    VISITING_HOURS = "VISITING_HOURS"

    def __str__(self) -> str:
        return str(self.value)
