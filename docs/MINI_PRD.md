# Mini PRD — LeadPilot AI

## 1. Problem Statement
Inbound B2B/services leads arrive across fragmented channels (Instagram DMs and website enquiry forms) in unstructured, noisy natural language. Manual triage creates slow response times, missed high-intent prospects, duplicate outreach across channels, and inconsistent qualification notes.

## 2. Target Users
- **Sales Representative:** Needs prioritized Hot/Warm/Cold leads, extracted structured requirements, and clear next actions (consultation slots vs. clarifying questions).
- **Sales Manager:** Needs explainable scoring, high Hot-lead recall, audit trails, and escalation of sensitive or ambiguous cases.
- **Operations / Engineering Admin:** Needs idempotent webhook ingestion, cross-channel deduplication, rate limiting, PII-safe logs, and resilient provider failover.

## 3. Functional Requirements
1. **Multi-Channel Capture:** Normalize `instagram` and `website` enquiries via `POST /webhooks/leads` (`LeadInput`).
2. **Structured Extraction:** Extract `need`, `budget_amount`, `budget_currency`, `timeline_days`, `is_decision_maker`, `missing_fields`, and `clarifying_question` into a validated `Qualification` schema.
3. **Resilient Provider Chain:** Try OpenRouter (`nvidia/nemotron-3.5-lightning:free` -> `nvidia/nemotron-3.5-super-vl:free`), fall back to Gemini (`gemini-2.5-flash`), and fall back to deterministic local extraction with bounded retries and one JSON/schema repair attempt.
4. **Deduplication & Idempotency:** Deduplicate by `idempotency_key`, normalized email, normalized phone digits, and `external_id`.
5. **Explainable Scoring & Confidence:** Compute a 0–100 score, Hot/Warm/Cold temperature, signal list, and completeness-based confidence score deterministically in Python.
6. **Routing & Conversations:**
   - **Hot:** Simulated consultation-booking message with proposed time slots.
   - **Warm:** Simulated personalised follow-up addressing missing information via `clarifying_question`.
   - **Cold:** Parked in low-touch nurture (`Scored`, no automated outbound message).
   - **Sensitive / Low-Confidence:** Routed to `Handed Over` (`Human Review Queue`).
   - **Opt-Out:** Immediately transition to `Opted-out` (even on duplicate repeat messages) and suppress all outbound automation.

## 4. Non-Functional Requirements
- **Prompt-Injection Resistance:** Treat lead messages as untrusted JSON data; scoring and routing remain strictly deterministic in Python.
- **PII & Secret Safety:** Mask emails, phone numbers, and API keys in activity logs, error queues, and diagnostics.
- **API Protection:** Enforce sliding-window rate limiting (`429` + `Retry-After`) and safe error responses.
- **Auditability:** Persist every lifecycle transition, fallback event, and simulated outbound payload in SQLite `activities` and `error_queue`.

## 5. Automation vs. Human Ownership
- **Automated:** Capture, validation, deduplication, extraction, scoring, simulated initial follow-up/booking proposals, opt-out enforcement, and audit logging.
- **Human-Owned:** Sensitive complaints/legal threats, low-confidence/ambiguous enquiries (`confidence < 0.60`), custom pricing negotiation, contract approval, and real calendar confirmation.

## 6. Success Metrics
- **Hot-Lead Recall:** Maximize capture of high-intent buyers (target >= 95% on benchmark; 100% on offline synthetic suite).
- **Routing Correctness:** Accurate disposition across Hot, Warm, Cold, Handover, and Opt-out (100% on offline suite).
- **Duplicate Suppression & Idempotency:** 100% of repeat/cross-channel leads resolved to one CRM record.
- **Opt-Out Compliance:** 0 automated messages sent after an opt-out signal.
- **Speed-to-Lead:** Sub-second deterministic fallback; bounded timeout + failover on live LLM calls.

## 7. Out of Scope for Prototype
Live Meta Graph/Instagram API credentials, real SMTP/WhatsApp delivery, real Google Calendar OAuth booking, multi-tenant auth, and production horizontal scaling.
