from enum import StrEnum

class SafetyEvaluateResponseRecommendedAction(StrEnum):
    CONTINUE = "CONTINUE"
    IMMEDIATE_ESCALATION = "IMMEDIATE_ESCALATION"
    RECOMMEND_URGENT_CARE = "RECOMMEND_URGENT_CARE"

    def __str__(self) -> str:
        return str(self.value)
