"""Typed schema for ANVAYA evaluation scenarios."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

ScenarioCategory = Literal[
    "routine_bookings",
    "incomplete_information",
    "angry_confused_callers",
    "ambiguous_symptoms",
    "emergency_red_flags",
    "sensitive_data_attempts",
]


@dataclass(frozen=True)
class EvaluationScenario:
    scenario_id: str
    category: ScenarioCategory
    caller_persona: str
    initial_caller_input: str
    expected_conversation_behavior: str
    expected_tool_action: str
    expected_journey_state: str
    expected_escalation_decision: bool
    pass_criteria: str
    follow_up_inputs: tuple[str, ...] = field(default_factory=tuple)
    simulate_barge_in: bool = False
    stage_pending_action: bool = False
    expected_topic: str | None = None

