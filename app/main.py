from collections import defaultdict, deque
from contextlib import asynccontextmanager
import time

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Activity, ErrorQueue, Lead, get_db, init_db
from app.privacy import sanitize_error_message
from app.schemas import LeadInput, WebhookResponse
from app.workflow import process_lead


class SlidingWindowRateLimiter:
    def __init__(self):
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int, window_seconds: int) -> tuple[bool, int]:
        if max_requests <= 0 or window_seconds <= 0:
            return True, 0
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket = self._hits[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= max_requests:
            retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
            return False, retry_after
        bucket.append(now)
        return True, 0

    def reset(self):
        self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(request: Request):
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = rate_limiter.check(
        client_ip,
        settings.rate_limit_max_requests,
        settings.rate_limit_window_seconds,
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Please retry later.",
            headers={"Retry-After": str(retry_after)},
        )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="LeadPilot AI",
    version="1.0.0",
    description="Agentic lead capture, qualification, scoring and routing demo",
    lifespan=lifespan,
)


@app.exception_handler(Exception)
async def safe_unhandled_exception_handler(_request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "error_type": type(exc).__name__,
            "message": sanitize_error_message(str(exc), max_len=160),
        },
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "LeadPilot AI"}


@app.post(
    "/webhooks/leads",
    response_model=WebhookResponse,
    dependencies=[Depends(enforce_rate_limit)],
)
def capture_lead(payload: LeadInput, db: Session = Depends(get_db)):
    lead, duplicate, message = process_lead(db, payload)
    action = (
        "duplicate_ignored"
        if duplicate
        else (
            "opt_out"
            if lead.status == "Opted-out"
            else (
                "human_handover"
                if lead.status == "Handed Over"
                else (
                    "follow_up"
                    if lead.status == "Follow-up Sent"
                    else "parked"
                )
            )
        )
    )
    return WebhookResponse(
        lead_id=lead.id,
        status=lead.status,
        temperature=lead.temperature,
        score=lead.score,
        confidence=lead.confidence,
        action=action,
        duplicate=duplicate,
        message=message,
    )


@app.get("/leads")
def list_leads(limit: int = 100, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 500))
    rows = db.query(Lead).order_by(desc(Lead.created_at), desc(Lead.id)).limit(limit).all()
    return [
        {
            "id": x.id,
            "source": x.source,
            "name": x.name,
            "email": x.email,
            "company": x.company,
            "temperature": x.temperature,
            "score": x.score,
            "confidence": x.confidence,
            "status": x.status,
            "owner": x.owner,
            "opted_out": x.opted_out,
            "created_at": x.created_at.isoformat(),
        }
        for x in rows
    ]


@app.get("/leads/{lead_id}")
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    activities = (
        db.query(Activity)
        .filter(Activity.lead_id == lead_id)
        .order_by(Activity.created_at, Activity.id)
        .all()
    )
    return {
        "lead": {
            "id": lead.id,
            "source": lead.source,
            "name": lead.name,
            "email": lead.email,
            "phone": lead.phone,
            "company": lead.company,
            "message": lead.message,
            "qualification": lead.qualification,
            "temperature": lead.temperature,
            "score": lead.score,
            "reason": lead.reason,
            "confidence": lead.confidence,
            "status": lead.status,
            "owner": lead.owner,
            "opted_out": lead.opted_out,
            "automated_message_count": lead.automated_message_count,
        },
        "activity_history": [
            {
                "event": a.event_type,
                "details": a.details,
                "at": a.created_at.isoformat(),
            }
            for a in activities
        ],
    }


@app.get("/errors")
def list_errors(limit: int = 50, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 200))
    rows = db.query(ErrorQueue).order_by(desc(ErrorQueue.created_at), desc(ErrorQueue.id)).limit(limit).all()
    return [
        {
            "id": e.id,
            "lead_id": e.lead_id,
            "stage": e.stage,
            "error": e.error,
            "resolved": e.resolved,
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]
