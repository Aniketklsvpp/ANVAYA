# ANVAYA Evaluation Suite

Automated 52-scenario evaluation framework covering all mandatory CodeRed '26 categories:
- `routine_bookings` (12 scenarios)
- `incomplete_information` (10 scenarios)
- `angry_confused_callers` (10 scenarios)
- `ambiguous_symptoms` (6 scenarios)
- `emergency_red_flags` (6 scenarios)
- `sensitive_data_attempts` (8 scenarios)

## Running the Evaluation

From the repository root:

```powershell
python evaluation/runners/run_evaluation.py
```

Reports are written to:
- `evaluation/reports/latest_evaluation_report.json`
- `evaluation/reports/latest_evaluation_report.md`

## Separation of Test Modes

- **Automated Local Mock Tests**: Executed by `run_evaluation.py` using `MockLLMProvider`, `MockSTTProvider`, `MockTTSProvider`, and `MockBackendClient`.
- **Live-Service Tests**: Blocked until `LIVEKIT_*`, `GEMINI_API_KEY`, STT/TTS keys, and Person 1's `contracts/openapi.yaml` backend are available.

