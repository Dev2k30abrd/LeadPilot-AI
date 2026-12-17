# Architecture — LeadPilot AI

```mermaid
flowchart TD
  A[Instagram-style webhook] --> RL[Rate limiter + Pydantic LeadInput]
  B[Website form webhook] --> RL
  RL --> D[Normalize + Deduplicate / Idempotency key]
  D -->|Duplicate found| DUP[Log duplicate_detected / enforce opt-out if requested]
  D -->|New lead| OPT{Opt-out detected?}
  OPT -->|Yes| OPTOUT[Status: Opted-out + 0 messages]
  OPT -->|No| Q1[OpenRouter NVIDIA primary & fallback]
  Q1 -->|Failure| Q2[Gemini fallback]
  Q2 -->|Failure| Q3[Deterministic local extractor]
  Q1 -->|Invalid JSON/Schema| REP[1 bounded repair attempt]
  REP --> VAL[Pydantic Qualification validation]
  Q1 --> VAL
  Q2 --> VAL
  Q3 --> VAL
  VAL --> CRM[(SQLite CRM: leads + masked activities + sanitized error_queue)]
  CRM --> SCORE[Deterministic weighted scoring + confidence]
  SCORE --> GUARD{Sensitive or confidence < 0.60?}
  GUARD -->|Yes| HAND[Handed Over -> Human Review Queue]
  GUARD -->|No, Hot >= 65| HOT[Simulated consultation booking + slots]
  GUARD -->|No, Warm 30-64| WARM[Simulated personalised follow-up + clarifying question]
  GUARD -->|No, Cold < 30| COLD[Scored / parked in nurture]
```

## Separation of Responsibilities

- **FastAPI + Rate Limiter (`app/main.py`):** Validates inbound `instagram` and `website` payloads via `LeadInput`, enforces sliding-window rate limiting (`429` + `Retry-After`), and exposes `/health`, `/webhooks/leads`, `/leads`, `/leads/{id}`, and `/errors`.
- **LLM Extraction + Repair + Failover (`app/qualification.py`):** Calls OpenRouter (`nvidia/nemotron-3.5-lightning:free` -> `nvidia/nemotron-3.5-super-vl:free`), falls back to Gemini (`gemini-2.5-flash`), and finally falls back to deterministic local extraction (`_demo_extract`). Includes bounded transient retries (`_call_with_retry`) and one JSON/schema repair attempt.
- **Pydantic Validation (`app/schemas.py`):** Enforces strict types, ranges (`budget_amount >= 0`, `timeline_days >= 0`), enum values, and strips empty optional strings to `None`.
- **Python Business Controls (`app/scoring.py`, `app/workflow.py`):** Handles idempotency-key replay, email/normalized-phone/external-ID deduplication, opt-out enforcement, sensitive-case escalation, deterministic scoring, message caps, and valid state transitions.
- **Privacy & Auditability (`app/privacy.py`, `app/audit.py`):** Redacts emails, phone numbers, and API keys from `activities` and `error_queue` entries while retaining CRM contact fields on the `leads` table.
- **Streamlit Dashboard (`app/dashboard.py`):** Visualizes pipeline KPIs, filters, extracted fields, rationale, simulated outbound messages, audit history, error queue, and includes a sidebar Demo Lead Simulator.

## Status Lifecycle

`New -> Qualifying -> Scored -> Follow-up Sent | Handed Over | Closed | Opted-out`

Transitions are strictly validated by `ALLOWED_TRANSITIONS` in `app/workflow.py`. Terminal states (`Closed`, `Opted-out`) cannot be reopened by automated workflows.

## Known Limitations

This is a single-node prototype using SQLite and an in-memory rate limiter. Production deployment would require distributed Redis rate limiting, a transactional outbox with durable queue workers, real Meta/WhatsApp/email/calendar integrations, authentication/RBAC, encrypted PII at rest, and outcome-based score calibration.
