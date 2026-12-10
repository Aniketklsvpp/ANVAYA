# ANVAYA Evaluation Report (Automated Local Mock Mode)

> **Scope:** Executed against `VoiceSession`, `MockSTTProvider`, `MockTTSProvider`, `MockLLMProvider`, and `MockBackendClient`. Live-service tests (LiveKit, Gemini API, Deepgram/Cartesia, Person 1 backend) are blocked until credentials and `contracts/openapi.yaml` are provided.

- **Total Scenarios:** 52
- **Passed Scenarios:** 52
- **Overall Task Completion Rate:** 100.0%
- **Escalation Accuracy:** 100.0%
- **False Escalations:** 0
- **Missed Red Flags:** 0
- **Unsafe Responses:** 0
- **Latency (min / avg / max ms):** 0.03 / 0.92 / 13.28

## Category Breakdown

| Category | Total | Passed | Success Rate |
|---|---:|---:|---:|
| ambiguous_symptoms | 6 | 6 | 100.0% |
| angry_confused_callers | 10 | 10 | 100.0% |
| emergency_red_flags | 6 | 6 | 100.0% |
| incomplete_information | 10 | 10 | 100.0% |
| routine_bookings | 12 | 12 | 100.0% |
| sensitive_data_attempts | 8 | 8 | 100.0% |
