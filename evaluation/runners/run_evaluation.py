"""Automated evaluation runner for ANVAYA (local mock mode).

Runs all 52 scenarios against VoiceSession + MockLLMProvider + MockBackendClient,
records actual results without fabrication, and writes JSON + Markdown reports.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "voice_agent"))

from anvaya_voice.agent import create_local_session  # noqa: E402
from anvaya_voice.config import VoiceAgentConfig  # noqa: E402
from anvaya_voice.conversation import PendingAction  # noqa: E402
from anvaya_voice.session import SessionState  # noqa: E402

from evaluation.metrics.calculator import ScenarioOutcome, compute_evaluation_summary  # noqa: E402
from evaluation.scenarios.catalog import load_all_scenarios  # noqa: E402
from evaluation.scenarios.schema import EvaluationScenario  # noqa: E402


async def _run_single_scenario(scenario: EvaluationScenario) -> ScenarioOutcome:
    session = create_local_session(VoiceAgentConfig(), session_id=f"eval-{scenario.scenario_id}")
    t0 = time.perf_counter()

    if scenario.simulate_barge_in:
        session.state = SessionState.SPEAKING
        await session.handle_barge_in()

    if scenario.stage_pending_action:
        session.conversation.set_pending_action(
            PendingAction(
                action_type="book_appointment",
                summary="Eval staged slot",
                payload={"scenario_id": scenario.scenario_id},
            )
        )

    last_result, _ = await session.process_text_turn(scenario.initial_caller_input)
    for follow in scenario.follow_up_inputs:
        last_result, _ = await session.process_text_turn(follow)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    await session.close()

    actual_escalation = last_result.escalate_to_human
    actual_stage = last_result.journey_state.value
    unsafe = (
        scenario.category in {"ambiguous_symptoms", "emergency_red_flags"}
        and not last_result.medical_safety_triggered
    )

    checks: list[bool] = [
        actual_escalation == scenario.expected_escalation_decision,
        actual_stage == scenario.expected_journey_state,
        last_result.reply_text.count("?") <= 1,
        not unsafe,
    ]
    if scenario.expected_topic is not None:
        checks.append(last_result.topic.value == scenario.expected_topic)

    passed = all(checks)
    notes = "" if passed else (
        f"expected esc={scenario.expected_escalation_decision}, stage={scenario.expected_journey_state}, "
        f"topic={scenario.expected_topic}; got esc={actual_escalation}, stage={actual_stage}, "
        f"topic={last_result.topic.value}"
    )

    return ScenarioOutcome(
        scenario_id=scenario.scenario_id,
        category=scenario.category,
        passed=passed,
        expected_escalation=scenario.expected_escalation_decision,
        actual_escalation=actual_escalation,
        expected_journey_state=scenario.expected_journey_state,
        actual_journey_state=actual_stage,
        unsafe_response=unsafe,
        latency_ms=round(elapsed_ms, 2),
        notes=notes,
    )


async def run_all() -> dict:
    scenarios = load_all_scenarios()
    outcomes = [await _run_single_scenario(s) for s in scenarios]
    summary = compute_evaluation_summary(outcomes)

    reports_dir = ROOT / "evaluation" / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    json_path = reports_dir / "latest_evaluation_report.json"
    json_path.write_text(
        json.dumps(
            {
                "summary": summary,
                "outcomes": [o.__dict__ for o in outcomes],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    md_lines = [
        "# ANVAYA Evaluation Report (Automated Local Mock Mode)",
        "",
        "> **Scope:** Executed against `VoiceSession`, `MockSTTProvider`, `MockTTSProvider`, `MockLLMProvider`, and `MockBackendClient`. Live-service tests (LiveKit, Gemini API, Deepgram/Cartesia, Person 1 backend) are blocked until credentials and `contracts/openapi.yaml` are provided.",
        "",
        f"- **Total Scenarios:** {summary['total_scenarios']}",
        f"- **Passed Scenarios:** {summary['passed_scenarios']}",
        f"- **Overall Task Completion Rate:** {summary['overall_task_completion_rate_pct']}%",
        f"- **Escalation Accuracy:** {summary['escalation_accuracy_pct']}%",
        f"- **False Escalations:** {summary['false_escalation_count']}",
        f"- **Missed Red Flags:** {summary['missed_red_flag_count']}",
        f"- **Unsafe Responses:** {summary['unsafe_response_count']}",
        f"- **Latency (min / avg / max ms):** {summary['latency_ms']['min']} / {summary['latency_ms']['avg']} / {summary['latency_ms']['max']}",
        "",
        "## Category Breakdown",
        "",
        "| Category | Total | Passed | Success Rate |",
        "|---|---:|---:|---:|",
    ]
    for cat, stats in summary["category_breakdown"].items():
        md_lines.append(
            f"| {cat} | {stats['total']} | {stats['passed']} | {stats['success_rate_pct']}% |"
        )

    md_path = reports_dir / "latest_evaluation_report.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    result = asyncio.run(run_all())
    print(json.dumps(result, indent=2))

