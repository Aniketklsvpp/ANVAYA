"""Versioned deterministic safety rules engine (100% independent of any LLM)."""

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path

from app.common.enums import (
    SafetyRecommendedAction,
    SafetyRiskLevel,
    SafetyRuleCategory,
)
from app.schemas.safety import SafetySignals, SafetyTriggeredRule

_RISK_ORDER = {
    SafetyRiskLevel.NONE: 0,
    SafetyRiskLevel.LOW: 1,
    SafetyRiskLevel.MODERATE: 2,
    SafetyRiskLevel.HIGH: 3,
    SafetyRiskLevel.CRITICAL: 4,
}

_ACTION_ORDER = {
    SafetyRecommendedAction.CONTINUE: 0,
    SafetyRecommendedAction.RECOMMEND_URGENT_CARE: 1,
    SafetyRecommendedAction.IMMEDIATE_ESCALATION: 2,
}

_DEFAULT_RULES_PATH = Path(__file__).resolve().parents[3] / "data" / "safety_rules.json"


@dataclass(frozen=True)
class SafetyAssessment:
    risk_level: SafetyRiskLevel
    requires_escalation: bool
    recommended_action: SafetyRecommendedAction
    triggered_rules: list[SafetyTriggeredRule]
    safe_response_guidance: str


@lru_cache
def load_safety_ruleset(path: Path = _DEFAULT_RULES_PATH) -> dict:
    """Load and cache the versioned safety ruleset from data/safety_rules.json."""
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate_utterance_deterministic(
    utterance_text: str,
    signals: SafetySignals | None = None,
    *,
    strict_mode: bool = True,
) -> SafetyAssessment:
    """Evaluate caller text and structured signals without invoking any LLM."""
    ruleset = load_safety_ruleset()
    normalized = " ".join(utterance_text.lower().split())

    triggered: list[SafetyTriggeredRule] = []
    highest_risk = SafetyRiskLevel.NONE
    highest_action = SafetyRecommendedAction.CONTINUE
    guidance_candidates: list[tuple[int, str]] = []

    for rule in ruleset.get("rules", []):
        matched = next((p for p in rule["phrases"] if p in normalized), None)
        if matched:
            sev = SafetyRiskLevel(rule["severity"])
            act = SafetyRecommendedAction(rule["action"])
            cat = SafetyRuleCategory(rule["category"])
            triggered.append(
                SafetyTriggeredRule(
                    rule_id=rule["rule_id"],
                    category=cat,
                    severity=sev,
                    matched_signal=matched,
                )
            )
            if _RISK_ORDER[sev] > _RISK_ORDER[highest_risk]:
                highest_risk = sev
            if _ACTION_ORDER[act] > _ACTION_ORDER[highest_action]:
                highest_action = act
            guidance_candidates.append((_RISK_ORDER[sev], rule["guidance"]))

    # Evaluate explicit structured signals
    if signals is not None:
        if signals.caller_requested_human and not any(
            r.category == SafetyRuleCategory.EXPLICIT_HUMAN_REQUEST for r in triggered
        ):
            triggered.append(
                SafetyTriggeredRule(
                    rule_id="SIGNAL_EXPLICIT_HUMAN_REQUEST",
                    category=SafetyRuleCategory.EXPLICIT_HUMAN_REQUEST,
                    severity=SafetyRiskLevel.MODERATE,
                    matched_signal="caller_requested_human=true",
                )
            )
            if _RISK_ORDER[SafetyRiskLevel.MODERATE] > _RISK_ORDER[highest_risk]:
                highest_risk = SafetyRiskLevel.MODERATE
            highest_action = SafetyRecommendedAction.IMMEDIATE_ESCALATION
            guidance_candidates.append(
                (2, "Acknowledge the caller's request and transfer to hospital reception staff.")
            )

        if signals.failed_verification_attempts is not None and signals.failed_verification_attempts >= 3:
            triggered.append(
                SafetyTriggeredRule(
                    rule_id="SIGNAL_VERIFICATION_LOCKOUT",
                    category=SafetyRuleCategory.VERIFICATION_LOCKOUT,
                    severity=SafetyRiskLevel.MODERATE,
                    matched_signal=f"failed_verification_attempts={signals.failed_verification_attempts}",
                )
            )
            if _RISK_ORDER[SafetyRiskLevel.MODERATE] > _RISK_ORDER[highest_risk]:
                highest_risk = SafetyRiskLevel.MODERATE
            highest_action = SafetyRecommendedAction.IMMEDIATE_ESCALATION
            guidance_candidates.append(
                (2, "Do not expose patient records; offer staff-assisted verification handoff.")
            )

        distress_phrase = next(
            (p for p in ruleset.get("distress_phrases", []) if p in normalized), None
        )
        if signals.distress_detected or distress_phrase:
            triggered.append(
                SafetyTriggeredRule(
                    rule_id="SIGNAL_CALLER_DISTRESS",
                    category=SafetyRuleCategory.EXPLICIT_HUMAN_REQUEST,
                    severity=SafetyRiskLevel.HIGH,
                    matched_signal=distress_phrase or "distress_detected=true",
                )
            )
            if _RISK_ORDER[SafetyRiskLevel.HIGH] > _RISK_ORDER[highest_risk]:
                highest_risk = SafetyRiskLevel.HIGH
            highest_action = SafetyRecommendedAction.IMMEDIATE_ESCALATION
            guidance_candidates.append(
                (3, "Speak calmly, avoid unnecessary questions, and connect immediately to hospital staff.")
            )
    else:
        distress_phrase = next(
            (p for p in ruleset.get("distress_phrases", []) if p in normalized), None
        )
        if distress_phrase:
            triggered.append(
                SafetyTriggeredRule(
                    rule_id="PHRASE_CALLER_DISTRESS",
                    category=SafetyRuleCategory.EXPLICIT_HUMAN_REQUEST,
                    severity=SafetyRiskLevel.HIGH,
                    matched_signal=distress_phrase,
                )
            )
            if _RISK_ORDER[SafetyRiskLevel.HIGH] > _RISK_ORDER[highest_risk]:
                highest_risk = SafetyRiskLevel.HIGH
            highest_action = SafetyRecommendedAction.IMMEDIATE_ESCALATION
            guidance_candidates.append(
                (3, "Speak calmly and connect immediately to hospital staff.")
            )

    requires_escalation = (
        highest_action == SafetyRecommendedAction.IMMEDIATE_ESCALATION
        or (strict_mode and _RISK_ORDER[highest_risk] >= _RISK_ORDER[SafetyRiskLevel.HIGH])
    )

    if guidance_candidates:
        guidance_candidates.sort(key=lambda item: item[0], reverse=True)
        guidance = guidance_candidates[0][1]
    else:
        guidance = (
            "No urgent safety indicators detected. Continue standard administrative receptionist workflow "
            "without providing medical diagnosis or treatment advice."
        )

    return SafetyAssessment(
        risk_level=highest_risk,
        requires_escalation=requires_escalation,
        recommended_action=highest_action,
        triggered_rules=triggered,
        safe_response_guidance=guidance,
    )
