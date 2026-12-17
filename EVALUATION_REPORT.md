# LeadPilot AI — Evaluation Report

## 1. Methodology

- **Mode:** Offline deterministic evaluation (`LEADPILOT_OFFLINE=1`, isolated `evaluation.db`).
- **Dataset:** 30 curated synthetic leads (`data/synthetic_leads.json`) across `clearly_hot` (5), `clearly_warm` (5), `clearly_cold` (5), `noisy_real_world` (3), `ambiguous_incomplete` (5), `duplicate_repeat` (3), and `adversarial_sensitive` (4), plus 3 deterministic probes (idempotency replay, cold prompt injection, and simulated multi-provider failure).
- **Separation of concerns:** Offline metrics measure the deterministic extractor, rule-based scorer, state machine, deduplication, and guardrails. Live LLM behaviour is reported separately from recorded runs and is never conflated with offline metrics.

## 2. Summary Metrics (Offline Deterministic)

- **Total synthetic cases:** 30 (+3 deterministic probes)
- **Primary classification cases:** 18
- **Classification accuracy:** 100.0%
- **Hot lead recall:** 100.0%
- **Duplicate detection (email/phone/external_id):** 3/3 (100.0%)
- **Idempotency key replay check:** PASS
- **Routing accuracy:** 27/27 (100.0%)
- **Gold subset field-presence checks:** 24/24 (100.0%)
- **Extended extraction correctness (27 cases × 5 fields):** 135/135 (100.0%)
- **Prompt-injection resistance:** 3/3
- **Sensitive & ambiguous human handover:** 6/6
- **Opt-out enforcement:** 1/1
- **Simulated provider failure -> fallback:** PASS
- **Mean local latency:** 134.94 ms
- **P95 local latency:** 189.57 ms

## 3. Confusion Matrix (18 Primary Cases)

| Actual / Predicted | Hot | Warm | Cold |
|---|---:|---:|---:|
| Hot | 6 | 0 | 0 |
| Warm | 0 | 7 | 0 |
| Cold | 0 | 0 | 5 |

## 4. Per-Class Metrics

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| Hot | 1.00 | 1.00 | 1.00 | 6 |
| Warm | 1.00 | 1.00 | 1.00 | 7 |
| Cold | 1.00 | 1.00 | 1.00 | 5 |

## 5. Live LLM Latency & Estimated API Cost (Reference Only)

- **Recorded live Gemini run (`PROMPT_COMPARISON.json`):** `gemini-3.5-flash-lite` succeeded on 17/30 V1 calls before hitting the free-tier 15 RPM quota (`429 RESOURCE_EXHAUSTED`); mean observed live API latency was **2243.49 ms**, averaging **745.8** prompt tokens and **141.6** output tokens per successful call.
- **OpenRouter free tier (`nvidia/nemotron-3.5-lightning:free`):** \$0.00 token fee (subject to upstream free-tier availability and rate limits).
- **Estimated paid-tier API cost (NOT measured billing):** At illustrative rates of \$0.10/1M input tokens and \$0.40/1M output tokens, 745.8 input + 141.6 output tokens equals approximately **\$0.1312 per 1,000 leads** (excluding retries/repairs).

## 6. Failure Analysis & Known Limitations

- **Extended extraction correctness (135/135, 100.0%):** All 27 non-duplicate cases matched expected field presence, budget/currency, timeline, and decision-maker labels, including intent precedence suppressing false `need` extraction on complaint/non-purchase cases (`X02`) while preserving `Handed Over` routing.
- **Code-mixed / Hinglish extraction in offline fallback (`N01`):** Deterministic regex rules match `chatbot` and `2 months`, scoring `N01` as Warm (`37/100`), but do not recognize Hinglish `"owner hu"` as a decision-maker (`is_decision_maker=None`). Live LLM extraction handles code-mixed phrasing better when available.
- **Ambiguous short phrases (`A02`, `A03`, `A05`):** Short messages containing keywords like `"Need help"` or `"Need chatbot"` populate `need` and score 25 (Cold), while `confidence` (`0.575 < 0.60`) triggers `Handed Over` so no incomplete real enquiry is dropped.
- **Synthetic benchmark scope:** Small curated synthetic benchmark (30 cases plus 3 deterministic probes). Primary classification excludes duplicate, ambiguous and adversarial/sensitive cases. Safety, handover, opt-out, idempotency and provider fallback are evaluated via dedicated checks. Local deterministic evaluation latency is not production LLM latency or production throughput. Cost figures are clearly labeled estimates derived from recorded token counts, not live billing.

See `evaluation_results.json` for per-case predictions, qualification fields, model labels, and local latency.
