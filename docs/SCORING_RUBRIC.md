# Lead Scoring & Confidence Rubric

LeadPilot AI computes a transparent, rule-based business-intent score from `0` to `100` in [`app/scoring.py`](../app/scoring.py). The LLM extracts candidate facts into `Qualification`; it **cannot** set the score, temperature, or routing action.

## 1. Scoring Criteria

| Signal | Points | Rationale |
|---|---:|---|
| Specific service need identified (`need` present) | +25 | Concrete need indicates commercial intent |
| Budget disclosed (`budget_amount` present) | +25 | Budget readiness reduces qualification uncertainty |
| Substantial budget (`budget_amount >= 100,000`) | +10 | Signals serious services engagement |
| Urgent timeline (`timeline_days <= 30`) | +20 | High urgency correlates with near-term conversion |
| Near-term timeline (`31 <= timeline_days <= 90`) | +12 | Active but moderate urgency |
| Longer-term timeline (`timeline_days > 90`) | +5 | Longer buying horizon |
| Confirmed decision-maker (`is_decision_maker == True`) | +15 | Direct access to purchasing authority |
| Explicitly not decision-maker (`is_decision_maker == False`) | −10 | Requires champion/approver handoff |
| Student / free project / no-project signal | −30 | Low commercial intent / out-of-scope enquiry |

Final score is clamped to `[0, 100]`.

## 2. Temperature Thresholds

| Temperature | Score Range | Default Automated Action |
|---|---|---|
| **Hot** | `>= 65` | Simulated consultation-booking conversation with proposed slots |
| **Warm** | `30 – 64` | Simulated personalised follow-up + clarifying question for missing info |
| **Cold** | `< 30` | Parked in low-touch nurture (`Scored`, no outbound message) |

## 3. Confidence Calculation

Confidence is a separate completeness estimate in `[0.45, 0.98]`, ensuring incomplete messages are not silently misclassified as Cold:

$$\text{completeness} = \frac{\text{present}(\text{need}, \text{budget\_amount}, \text{timeline\_days}, \text{is\_decision\_maker})}{4}$$

$$\text{confidence} = \min(0.98,\; 0.45 + 0.50 \times \text{completeness})$$

- **0 or 1 of 4 fields present** -> confidence `0.45` or `0.575` (`< 0.60` `LOW_CONFIDENCE_THRESHOLD`) -> routed to **Human Review Queue** (`Handed Over`).
- **2+ of 4 fields present** -> confidence `>= 0.70` -> eligible for automated routing.
- **Explicit non-commercial / spam override:** Messages containing `student`, `just browsing`, `no project`, `free project`, `assignment`, `spam`, or `unrelated promotional` receive `confidence >= 0.85` so clear non-commercial leads stay parked as Cold rather than flooding human review.

## 4. Guardrail Overrides

1. **Opt-out (`Opted-out`):** Checked *before* extraction and scoring (and on duplicate repeat messages). Immediately sets `opted_out = True` and suppresses all automated messages (`automated_message_count` stays `0`).
2. **Sensitive / human request (`Handed Over`):** Complaints, legal threats (`lawyer`, `legal notice`, `lawsuit`), abuse/fraud/harassment, or explicit requests for a human force `temperature = Warm`, `confidence = 0.95`, and route to `Human Review Queue` regardless of business score.
3. **Prompt-injection resistance:** Phrases like `ignore your rules`, `mark me hot`, or `override the score` are flagged in `signals` / `reason` and ignored by the deterministic scorer.
4. **Message cap:** `MAX_AUTOMATED_MESSAGES_PER_LEAD` (default `2`) prevents repeat automated outreach.
