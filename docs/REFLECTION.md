# Engineering Reflection — LeadPilot AI

## Key Design Decisions

1. **Strict boundary between LLM extraction and deterministic business logic:**
   Using LLMs exclusively for unstructured fact extraction (`Qualification` JSON) while keeping scoring, confidence thresholds, state transitions, deduplication, and opt-outs in Python eliminates prompt-injection control over business outcomes and makes every routing decision auditable.
2. **Multi-provider failover chain with schema validation and repair:**
   Attempting OpenRouter (`nvidia/nemotron-3.5-lightning:free` -> `nvidia/nemotron-3.5-super-vl:free`), then Google Gemini (`gemini-2.5-flash`), and finally deterministic rules (`_demo_extract`) ensures the pipeline never crashes during upstream API outages or free-tier `429` rate limits. Adding a single bounded JSON/schema repair attempt catches occasional formatting slips without creating infinite retry loops.
3. **Privacy-by-design in observability:**
   While the CRM `leads` table keeps contact details for sales reps, `app/privacy.py` masks emails, phone digits, message previews, and API keys before writing to `activities` or `error_queue`.

## Trade-Offs Made

- **SQLite + in-memory rate limiting vs. Postgres + Redis:** Chosen for zero-infrastructure local setup and reproducibility; trade-off is single-process concurrency and non-persistent rate-limit counters across restarts.
- **Rule-based scoring weights vs. learned propensity model:** Transparent `+25/+25/+10/+20/+15` rules are immediately explainable to sales teams on day one, at the cost of requiring manual calibration once historical win/loss CRM data accumulates.
- **Simulated outbound messaging:** Essential so synthetic evaluations and live demos never dispatch real emails or DMs, though real webhook delivery reliability (retries, dead-letter outbox) is only modeled structurally.

## Known Limitations

- **Fallback extractor precision:** While intent-precedence rules prevent complaints, negative sentiment, and support requests from matching purchase verbs like `"want"`, deterministic regexes remain narrower than live LLMs on code-mixed phrasing (e.g., Hinglish `"owner hu"` in `N01`). Independent safety guardrails mitigate risk on sensitive messages.
- **Synthetic dataset size:** The 30-case dataset covers key classes and adversarial paths cleanly, but is not a substitute for production traffic distributions across diverse industries and languages.
- **Live prompt comparison quota:** During the recorded Gemini V1 vs. V2 run (`PROMPT_COMPARISON.json`), 17/30 V1 calls succeeded before hitting the free-tier 15 RPM quota (`429 RESOURCE_EXHAUSTED`), leaving V2 uncompleted without throttling between requests.

## Future Improvements

1. Add request pacing / token-bucket throttling to `scripts/compare_prompts.py` so multi-variant live benchmarks complete within free-tier RPM limits.
2. Replace SQLite + synchronous webhook processing with a transactional outbox and background worker queue (e.g., Celery / BullMQ / Temporal) for real Meta, SMTP, and Calendar integrations.
3. Introduce human-in-the-loop CRM outcome tracking (`Won` / `Lost`) to empirically calibrate scoring thresholds and confidence cutoffs.
4. Add authentication (API keys / HMAC webhook signature verification for Meta & web forms) and encrypted PII columns at rest.
