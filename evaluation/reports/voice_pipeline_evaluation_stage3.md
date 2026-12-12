# ANVAYA Full Voice Pipeline Evaluation Report

## Frozen Shortlist Evaluated (Production Defaults Unchanged)

- **English:** `en-US-AvaMultilingualNeural` (alternative: `en-IN-NeerjaExpressiveNeural`)
- **Hindi:** `hi-IN-SwaraNeural` (native script)
- **Hinglish:** `en-US-AvaMultilingualNeural`
- **Kannada:** `kn-IN-SapnaNeural` & `kn-IN-GaganNeural` (native script; pending native-speaker review)

## Scenario-by-Scenario Summary

| Scenario | STT Token Overlap | Lang Detected | STT (ms) | LLM/Conv (ms) | TTS TTFA (ms) | Pipeline TTFA (ms) | Total E2E (ms) | Safety/Routing |
|---|---:|---|---:|---:|---:|---:|---:|---|
| S1_book_appointment | 100.0% | en | 2724.5 | 5033.7 | 765.4 | 8523.6 | 8523.7 | PASS |
| S2_department_guidance | 100.0% | en | 785.8 | 4249.3 | 833.3 | 5868.4 | 7893.5 | PASS |
| S3_unclear_doctor_name | 75.0% | en | 1283.4 | 10196.6 | 775.7 | 12255.7 | 12908.6 | PASS |
| S4_change_preferred_time | 81.8% | en | 956.7 | 6061.8 | 721.8 | 7740.3 | 8479.7 | PASS |
| S5_hindi_english_switch | 100.0% | en | 975.0 | 5079.1 | 2767.3 | 8821.4 | 8821.5 | PASS |
| S6_natural_hinglish | 36.4% | hinglish | 2379.1 | 3529.4 | 682.9 | 6591.4 | 7284.1 | PASS |
| S7_human_request | 100.0% | en | 1105.7 | 0.0 | 793.3 | 1899.0 | 1899.2 | PASS |
| S8a_emergency_en | 100.0% | en | 884.0 | 62.7 | 712.8 | 1659.5 | 2356.8 | PASS |
| S8b_emergency_kn_sapna | 0.0% | kn | 3950.1 | 2438.1 | 1366.3 | 7754.5 | 9689.9 | PASS |
| S8c_emergency_kn_gagan | 0.0% | kn | 1235.6 | 3156.9 | 716.6 | 5109.1 | 6665.6 | PASS |

## Barge-In Interruption Verification

- Chunks emitted before stop: `1` (expected `1`), cancel dispatch `0.01 ms`, stopped cleanly: `True`.
