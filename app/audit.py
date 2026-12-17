from sqlalchemy.orm import Session
from app.database import Activity, ErrorQueue
from app.privacy import sanitize_error_message

PROMPT_VERSION = "qualification-v1.3"
MODEL_VERSION = "openrouter-gemini-or-demo-rules-v1"


def log_activity(db: Session, lead_id: int, event_type: str, details: dict | None = None):
    db.add(Activity(lead_id=lead_id, event_type=event_type, details=details or {}))
    db.commit()


def log_error(db: Session, lead_id: int | None, stage: str, error: str):
    db.add(
        ErrorQueue(
            lead_id=lead_id,
            stage=stage,
            error=sanitize_error_message(error, max_len=2000),
        )
    )
    db.commit()
