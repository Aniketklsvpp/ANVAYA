"""Safety evaluation schemas matching contracts/openapi.yaml."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.common.enums import (
    SafetyRecommendedAction,
    SafetyRiskLevel,
    SafetyRuleCategory,
)


class SafetySignals(BaseModel):
    failed_verification_attempts: int | None = Field(default=None, ge=0)
    caller_requested_human: bool | None = None
    distress_detected: bool | None = None


class SafetyEvaluateRequest(BaseModel):
    call_id: UUID
    journey_id: UUID | None = None
    utterance_text: str = Field(..., min_length=1, max_length=4000)
    language: str = Field(default="en", max_length=16)
    signals: SafetySignals | None = None


class SafetyTriggeredRule(BaseModel):
    rule_id: str
    category: SafetyRuleCategory
    severity: SafetyRiskLevel
    matched_signal: str


class SafetyEvaluateResponse(BaseModel):
    evaluation_id: UUID
    risk_level: SafetyRiskLevel
    requires_escalation: bool
    recommended_action: SafetyRecommendedAction
    triggered_rules: list[SafetyTriggeredRule]
    safe_response_guidance: str
    evaluated_by: Literal["DETERMINISTIC_RULES_ENGINE"]
