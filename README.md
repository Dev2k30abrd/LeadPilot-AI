# LeadPilot AI — Agentic Lead Qualification & Automation

An end-to-end **AI Engineer (AI Workflows)** submission project demonstrating an agentic yet deterministically governed lead lifecycle: **Capture → Deduplicate → Qualify → Score → Route/Act → Audit**.

> **Runs cleanly both live and offline:** Live mode tries **OpenRouter NVIDIA** (`nvidia/nemotron-3.5-lightning:free` with failover to `nvidia/nemotron-3.5-super-vl:free`), falls back to **Google Gemini** (`gemini-2.5-flash`), and falls back seamlessly to a **deterministic local extractor** (`LEADPILOT_OFFLINE=1` or when no API keys are set).

## Features

- **Multi-Channel Lead Capture:** Normalizes Instagram-style and website-style webhook payloads (`POST /webhooks/leads`) using Pydantic `LeadInput`.
- **Structured Extraction + Repair:** Extracts `need`, `budget_amount`, `budget_currency`, `timeline_days`, `is_decision_maker`, `missing_fields`, and `clarifying_question` into a validated `Qualification` schema with bounded retry and one JSON/schema repair attempt.
- **Explainable Scoring & Confidence:** Transparent weighted rubric (`0–100`, Hot/Warm/Cold) plus completeness confidence computed deterministically in Python—never delegated to the LLM.
- **Deduplication & Idempotency:** Suppresses duplicate submissions via `idempotency_key`, normalized email, normalized phone digits, and `external_id`.
- **Automated Routing & Conversations (Simulated):**
  - **Hot (`>= 65`):** Simulated consultation-booking reply with proposed time slots.
  - **Warm (`30–64`):** Simulated personalised follow-up addressing missing fields via `clarifying_question`.
  - **Cold (`< 30`):** Parked in low-touch nurture (`Scored`, no outbound message).
  - **Sensitive / Low-Confidence (`< 0.60`):** Escalated to `Handed Over` (`Human Review Queue`).
- **Safety, Rate Limiting & PII Protection:** Immediate opt-out enforcement (including on duplicate repeat messages), prompt-injection resistance, message caps, sliding-window rate limiting (`429` + `Retry-After`), sanitized `error_queue`, and PII masking in `activities` and logs.
- **Streamlit CRM Dashboard:** Pipeline table, temperature/status/search filters, lead inspection, audit trail, error queue viewer, and a built-in **Demo Lead Simulator**.
- **Reproducible Evaluation & Tests:** 38 offline deterministic pytest cases and a 30-case (+3 probe) offline evaluation harness.

## Project Structure

```text
app/
  main.py            # FastAPI app, lifespan, rate limiter, endpoints
  workflow.py        # Deduplication, lifecycle transitions, routing, simulated replies
  qualification.py   # OpenRouter -> Gemini -> deterministic extraction, retry & repair
  scoring.py         # Rule-based score, confidence, opt-out/sensitive/injection detectors
  schemas.py         # Pydantic request, qualification, score, and response schemas
  database.py        # SQLAlchemy models (Lead, Activity, ErrorQueue)
  privacy.py         # Email/phone/PII/API-key masking for logs and audit trails
  audit.py           # Activity and sanitized error queue helpers
  config.py          # Pydantic Settings loaded from .env
  dashboard.py       # Streamlit CRM dashboard + Demo Lead Simulator
data/
  synthetic_leads.json
prompts/
  PROMPT_PACK.md
  qualification_v1.md
  qualification_v2.md
docs/
  ARCHITECTURE.md
  SCORING_RUBRIC.md
  MINI_PRD.md
  DEMO_SCRIPT.md
  REFLECTION.md
scripts/
  run_evaluation.py
  compare_prompts.py
  test_live_provider.py
  test_openrouter.py
tests/
  conftest.py
  test_api.py
  test_qualification.py
  test_workflow.py
```

## Quick Start (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

### Start the FastAPI Backend

```powershell
# Offline deterministic mode (no API keys required):
$env:LEADPILOT_OFFLINE="1"
uvicorn app.main:app --reload
```

Or omit `LEADPILOT_OFFLINE` with `OPENROUTER_API_KEY` / `GEMINI_API_KEY` set in `.env` to use live LLM extraction.

- Swagger API Docs: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/health`

### Start the Streamlit Dashboard (Second Terminal)

```powershell
.venv\Scripts\Activate.ps1
streamlit run app/dashboard.py
```

### Streamlit Community Cloud Deployment Notes

- **Entry point:** `app/dashboard.py`.
- **Database path:** Local development uses `sqlite:///./leadpilot.db`. When running on a read-only or `/mount/src` container without `DATABASE_URL` set, LeadPilot automatically falls back to `/tmp/leadpilot.db` (ephemeral demo storage that resets across app restarts or redeployments). For persistent cloud storage, set `DATABASE_URL` in Streamlit Secrets to an external database (e.g., PostgreSQL).
- **Python version:** Streamlit Community Cloud ignores `runtime.txt`; select **Python 3.11** in Streamlit Cloud **Advanced settings** when deploying or rebooting.

## Configuration (`.env`)

See [`.env.example`](.env.example). Never commit `.env` or API keys.

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | *(empty)* | Primary live provider (OpenRouter) |
| `OPENROUTER_MODEL` | `nvidia/nemotron-3.5-lightning:free` | Primary OpenRouter model |
| `OPENROUTER_FALLBACK_MODEL` | `nvidia/nemotron-3.5-super-vl:free` | Secondary OpenRouter model |
| `GEMINI_API_KEY` | *(empty)* | Secondary fallback provider (Google Gemini) |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model name |
| `LEADPILOT_OFFLINE` | `0` | Force deterministic local extractor (`1`/`true`) |
| `DATABASE_URL` | `sqlite:///./leadpilot.db` | SQLAlchemy database connection URL |
| `LOW_CONFIDENCE_THRESHOLD` | `0.60` | Confidence threshold below which leads escalate to human review |
| `MAX_AUTOMATED_MESSAGES_PER_LEAD` | `2` | Outbound automated message cap per lead |
| `LLM_TIMEOUT_SECONDS` | `15.0` | Timeout in seconds for live LLM API calls |
| `LLM_MAX_RETRIES` | `1` | Bounded retry count on transient LLM API errors |
| `RATE_LIMIT_MAX_REQUESTS` | `60` | Max `/webhooks/leads` requests per window per client IP |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Sliding rate-limit window in seconds |

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Service health check |
| `POST` | `/webhooks/leads` | Capture, qualify, score, deduplicate, and route a lead |
| `GET` | `/leads` | List CRM lead summaries |
| `GET` | `/leads/{lead_id}` | Full lead record and masked activity history |
| `GET` | `/errors` | Inspect sanitized provider/workflow errors |

## Testing & Evaluation

```powershell
# Run full deterministic offline unit & API test suite
pytest -q

# Run reproducible 30-case + 3-probe offline evaluation (writes EVALUATION_REPORT.md & evaluation_results.json)
python scripts/run_evaluation.py
```

### Live Verification & Prompt Comparison (Optional, Requires Keys)

```powershell
python scripts/test_live_provider.py
python scripts/test_openrouter.py
python scripts/compare_prompts.py
```

> **Evaluation honesty:** Offline deterministic metrics (`EVALUATION_REPORT.md`) measure the local extractor, scoring rules, routing, deduplication, and guardrails—they are **not** live LLM benchmarks. Live latency and token usage from a recorded Gemini run are reported separately in `PROMPT_COMPARISON.md`, and API cost figures are explicitly marked as estimates.

## Submission Deliverables

- **Architecture:** [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- **Prompt Pack:** [`prompts/PROMPT_PACK.md`](prompts/PROMPT_PACK.md), [`prompts/qualification_v1.md`](prompts/qualification_v1.md), [`prompts/qualification_v2.md`](prompts/qualification_v2.md)
- **Scoring Rubric:** [`docs/SCORING_RUBRIC.md`](docs/SCORING_RUBRIC.md)
- **Evaluation Report:** [`EVALUATION_REPORT.md`](EVALUATION_REPORT.md) & [`evaluation_results.json`](evaluation_results.json)
- **Mini PRD:** [`docs/MINI_PRD.md`](docs/MINI_PRD.md)
- **Demo Script:** [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md)
- **Reflection:** [`docs/REFLECTION.md`](docs/REFLECTION.md)
- **Live Demo** (https://leadpilot-ai-6spqz3mgdkcruzxmsbv3sz.streamlit.app/)
