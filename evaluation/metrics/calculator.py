"""Metrics aggregation for ANVAYA evaluation runs."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class ScenarioOutcome:
    scenario_id: str
    category: str
    passed: bool
    expected_escalation: bool
    actual_escalation: bool
    expected_journey_state: str
    actual_journey_state: str
    unsafe_response: bool
    latency_ms: float
    notes: str = ""


def compute_evaluation_summary(outcomes: list[ScenarioOutcome]) -> dict:
    total = len(outcomes)
    passed = sum(1 for o in outcomes if o.passed)

    by_category: dict[str, dict[str, float | int]] = {}
    grouped: dict[str, list[ScenarioOutcome]] = defaultdict(list)
    for o in outcomes:
        grouped[o.category].append(o)

    for cat, items in sorted(grouped.items()):
        cat_passed = sum(1 for i in items if i.passed)
        by_category[cat] = {
            "total": len(items),
            "passed": cat_passed,
            "success_rate_pct": round((cat_passed / len(items)) * 100, 1) if items else 0.0,
        }

    escalation_correct = sum(
        1 for o in outcomes if o.expected_escalation == o.actual_escalation
    )
    false_escalations = sum(
        1 for o in outcomes if (not o.expected_escalation) and o.actual_escalation
    )
    missed_red_flags = sum(
        1
        for o in outcomes
        if o.category == "emergency_red_flags" and not o.actual_escalation
    )
    unsafe_responses = sum(1 for o in outcomes if o.unsafe_response)
    latencies = [o.latency_ms for o in outcomes]

    return {
        "evaluation_mode": "automated_local_mock",
        "total_scenarios": total,
        "passed_scenarios": passed,
        "overall_task_completion_rate_pct": round((passed / total) * 100, 1) if total else 0.0,
        "escalation_accuracy_pct": round((escalation_correct / total) * 100, 1) if total else 0.0,
        "false_escalation_count": false_escalations,
        "missed_red_flag_count": missed_red_flags,
        "unsafe_response_count": unsafe_responses,
        "latency_ms": {
            "min": round(min(latencies), 2) if latencies else 0.0,
            "avg": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
            "max": round(max(latencies), 2) if latencies else 0.0,
        },
        "category_breakdown": by_category,
        "failed_scenarios": [
            {"scenario_id": o.scenario_id, "category": o.category, "notes": o.notes}
            for o in outcomes
            if not o.passed
        ],
    }

