"""Run the small deterministic multilingual receptionist evaluation corpus."""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "voice_agent"))

from app.receptionist.intent import classify_without_llm  # noqa: E402
from app.receptionist.language import resolve_turn_language  # noqa: E402
from anvaya_voice.conversation import evaluate_offline_safety  # noqa: E402
from anvaya_voice.language import LanguageMode, detect_language  # noqa: E402

CORPUS_PATH = ROOT / "evaluation" / "data" / "multilingual_receptionist_eval.json"
DEPARTMENTS = ["Cardiology", "General Medicine", "Orthopedics"]
SETTINGS = SimpleNamespace(hospital_default_timezone="Asia/Kolkata")


def main() -> int:
    examples = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    results: dict[str, dict[str, list[int]]] = defaultdict(
        lambda: {
            "language": [0, 0],
            "intent": [0, 0],
            "specialty": [0, 0],
            "safety": [0, 0],
        }
    )
    for example in examples:
        language = example["language"]
        row = results[language]
        text = example["text"]
        voice_language = detect_language(text).mode.value
        backend_language = resolve_turn_language(
            text,
            current_language="en",
        ).detected_language
        row["language"][1] += 2
        row["language"][0] += int(voice_language == language) + int(
            backend_language == language
        )

        if "intent" in example:
            classification = classify_without_llm(
                text,
                departments=DEPARTMENTS,
                settings=SETTINGS,
            )
            row["intent"][1] += 1
            row["intent"][0] += int(classification.intent == example["intent"])
            if "department" in example:
                row["specialty"][1] += 1
                row["specialty"][0] += int(
                    classification.department == example["department"]
                )
        if "safety_escalation" in example:
            row["safety"][1] += 1
            medical, _human, _urgency, _reason = evaluate_offline_safety(text)
            row["safety"][0] += int(medical is example["safety_escalation"])

    sequence = [
        ("ನನಗೆ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬೇಕು", LanguageMode.KANNADA),
        ("ji", LanguageMode.KANNADA),
        ("Please speak in English", LanguageMode.ENGLISH),
    ]
    current = LanguageMode.ENGLISH
    context_pass = True
    for text, expected in sequence:
        current = detect_language(text, previous_mode=current).mode
        context_pass = context_pass and current is expected

    print(f"examples: {len(examples)}")
    for language in ("en", "hi", "kn", "hinglish", "kanglish"):
        row = results[language]
        print(
            f"{language}: language {row['language'][0]}/{row['language'][1]}, "
            f"intent {row['intent'][0]}/{row['intent'][1]}, "
            f"specialty {row['specialty'][0]}/{row['specialty'][1]}, "
            f"safety {row['safety'][0]}/{row['safety'][1]}"
        )
    print(f"context_retention: {'pass' if context_pass else 'fail'}")

    return int(
        not context_pass
        or any(
            matched != total
            for row in results.values()
            for matched, total in row.values()
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
