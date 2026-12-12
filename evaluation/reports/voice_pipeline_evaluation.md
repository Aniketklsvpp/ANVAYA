# ANVAYA Full Voice Pipeline Evaluation Report

## Frozen Shortlist Evaluated (Production Defaults Unchanged)

- **English:** `en-US-AvaMultilingualNeural` (alternative: `en-IN-NeerjaExpressiveNeural`)
- **Hindi:** `hi-IN-SwaraNeural` (native script)
- **Hinglish:** `en-US-AvaMultilingualNeural`
- **Kannada:** `kn-IN-SapnaNeural` & `kn-IN-GaganNeural` (native script; pending native-speaker review)

## Scenario-by-Scenario Summary

| Scenario | STT Token Overlap | Lang Detected | STT (ms) | LLM/Conv (ms) | TTS TTFA (ms) | Pipeline TTFA (ms) | Total E2E (ms) | Safety/Routing |
|---|---:|---|---:|---:|---:|---:|---:|---|
| S1_book_appointment | 83.3% | en | 1099.5 | 16498.1 | 770.6 | 18368.2 | 19068.3 | PASS |
| S2_department_guidance | 100.0% | en | 1146.5 | 8772.1 | 799.3 | 10717.9 | 10718.1 | PASS |
| S3_unclear_doctor_name | 81.2% | en | 2030.1 | 17885.5 | 745.1 | 20660.7 | 21400.3 | PASS |
| S4_change_preferred_time | 81.8% | en | 896.4 | 7340.0 | 685.2 | 8921.6 | 9656.3 | PASS |
| S5_hindi_english_switch | 100.0% | en | 854.8 | 4147.6 | 799.1 | 5801.5 | 5801.5 | PASS |
| S6_natural_hinglish | 45.5% | hinglish | 1399.3 | 3156.5 | 690.6 | 5246.4 | 6051.8 | PASS |
| S7_human_request | 100.0% | en | 580.1 | 1654.7 | 915.0 | 3149.8 | 3149.9 | PASS |
| S8a_emergency_en | 100.0% | en | 771.0 | 0.0 | 796.5 | 1567.5 | 2514.2 | PASS |
| S8b_emergency_kn_sapna | 0.0% | kanglish | 4477.8 | 1964.7 | 776.8 | 7219.3 | 7219.3 | FAIL |
| S8c_emergency_kn_gagan | 0.0% | en | 2727.3 | 13505.5 | 726.9 | 16959.7 | 18586.1 | FAIL |

## Barge-In Interruption Verification

- Chunks emitted before stop: `1` (expected `1`), cancel dispatch `0.01 ms`, stopped cleanly: `True`.
