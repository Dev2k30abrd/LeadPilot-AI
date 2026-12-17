import re
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.audit import log_activity, log_error
from app.config import settings
from app.database import Lead
from app.privacy import (
    mask_message_preview,
    redact_pii_text,
    sanitize_qualification_for_log,
)
from app.qualification import qualify_with_diagnostics
from app.schemas import LeadInput, Qualification, ScoreResult
from app.scoring import detect_opt_out, detect_sensitive, score_lead

ALLOWED_TRANSITIONS = {
    "New": {"Qualifying", "Opted-out", "Handed Over"},
    "Qualifying": {"Scored", "Handed Over", "Opted-out"},
    "Scored": {"Follow-up Sent", "Handed Over", "Closed", "Opted-out"},
    "Follow-up Sent": {"Handed Over", "Closed", "Opted-out"},
    "Handed Over": {"Closed", "Opted-out"},
    "Closed": set(),
    "Opted-out": set(),
}


def transition(lead: Lead, new_status: str):
    if new_status not in ALLOWED_TRANSITIONS.get(lead.status, set()):
        raise ValueError(
            f"Invalid status transition: {lead.status} -> {new_status}"
        )
    lead.status = new_status


def _normalize_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    cleaned = re.sub(r"[\s\-()]+", "", phone.strip())
    return cleaned or None


def _phone_digits(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    return digits if len(digits) >= 7 else None


def _find_duplicate(db: Session, data: LeadInput) -> tuple[Lead | None, str | None]:
    if data.idempotency_key:
        existing = (
            db.query(Lead)
            .filter(Lead.idempotency_key == data.idempotency_key)
            .first()
        )
        if existing:
            return existing, "idempotency_key"

    clauses = []
    if data.email:
        clauses.append(Lead.email == data.email.lower().strip())
    norm_phone = _normalize_phone(data.phone)
    if norm_phone:
        clauses.append(Lead.phone == norm_phone)
    if data.external_id:
        clauses.append(Lead.external_id == data.external_id)

    if clauses:
        existing = db.query(Lead).filter(or_(*clauses)).first()
        if existing:
            return existing, "identity"

    incoming_digits = _phone_digits(data.phone)
    if incoming_digits:
        # Fallback digit match handles formatting/country-code variations cleanly.
        candidates = db.query(Lead).filter(Lead.phone.is_not(None)).all()
        for candidate in candidates:
            existing_digits = _phone_digits(candidate.phone)
            if existing_digits and (
                existing_digits == incoming_digits
                or existing_digits.endswith(incoming_digits)
                or incoming_digits.endswith(existing_digits)
            ):
                return candidate, "phone_normalized"

    return None, None


def _build_outbound_payload(
    lead: Lead,
    qualification: Qualification,
    score: ScoreResult,
    action: str,
) -> dict:
    first_name = (lead.name or "there").split()[0]
    need_label = redact_pii_text(
        qualification.need or "your AI project enquiry", max_len=120
    )

    if action == "consultation_booking":
        slots = [
            "Tomorrow 11:00 AM IST",
            "Tomorrow 3:30 PM IST",
            "Day After Tomorrow 10:30 AM IST",
        ]
        reply = (
            f"Hi {first_name}, thank you for sharing your requirements for "
            f"{need_label[:120]}. We would love to schedule a 20-minute "
            f"consultation with our solution lead. Available slots: "
            f"{', '.join(slots)}."
        )
        if qualification.clarifying_question:
            reply += f" Quick question ahead of the call: {qualification.clarifying_question}"
        return {
            "action": action,
            "outbound_reply": reply,
            "proposed_slots": slots,
            "booking_status": "proposed_simulated",
            "delivery": "simulated",
        }

    # Warm lead personalised follow-up with missing-information handling.
    reply = (
        f"Hi {first_name}, thanks for reaching out regarding "
        f"{need_label[:120]}. We can share relevant examples and pricing ranges."
    )
    if qualification.clarifying_question:
        reply += f" To tailor this for you: {qualification.clarifying_question}"
    return {
        "action": action,
        "outbound_reply": reply,
        "missing_fields": qualification.missing_fields,
        "clarifying_question": qualification.clarifying_question,
        "delivery": "simulated",
    }


def process_lead(db: Session, data: LeadInput):
    existing, match_type = _find_duplicate(db, data)
    if existing:
        if detect_opt_out(data.message):
            existing.opted_out = True
            if existing.status in ALLOWED_TRANSITIONS and "Opted-out" in ALLOWED_TRANSITIONS[existing.status]:
                transition(existing, "Opted-out")
            db.commit()
            log_activity(
                db,
                existing.id,
                "opt_out",
                {
                    "source": data.source.value,
                    "via_duplicate_match": match_type,
                },
            )
            return (
                existing,
                True,
                "Duplicate lead matched; opt-out recorded and automated messaging disabled",
            )

        log_activity(
            db,
            existing.id,
            "duplicate_detected",
            {
                "incoming_source": data.source.value,
                "match_type": match_type,
            },
        )
        return existing, True, "Duplicate lead matched to existing CRM record"

    lead = Lead(
        source=data.source.value,
        external_id=data.external_id,
        idempotency_key=data.idempotency_key,
        name=data.name,
        email=(data.email.lower().strip() if data.email else None),
        phone=_normalize_phone(data.phone),
        company=data.company,
        message=data.message,
        status="New",
        owner=None,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)

    log_activity(
        db,
        lead.id,
        "captured",
        {
            "source": data.source.value,
            "message_masked": mask_message_preview(data.message),
        },
    )

    try:
        if detect_opt_out(data.message):
            lead.opted_out = True
            transition(lead, "Opted-out")
            db.commit()
            log_activity(
                db,
                lead.id,
                "opt_out",
                {"source": data.source.value},
            )
            return lead, False, "Opt-out recorded; no automated messages will be sent"

        transition(lead, "Qualifying")
        db.commit()

        qualification, model_version, prompt_version, diagnostics = (
            qualify_with_diagnostics(
                lead.name, lead.email, lead.phone, lead.company, lead.message
            )
        )

        for err_info in diagnostics.get("provider_errors", []):
            log_error(
                db,
                lead.id,
                f"provider_{err_info['provider']}",
                err_info["error"],
            )
        if diagnostics.get("provider_errors"):
            log_activity(
                db,
                lead.id,
                "provider_fallback",
                {
                    "selected_model": model_version,
                    "failed_providers": [
                        e["provider"] for e in diagnostics["provider_errors"]
                    ],
                },
            )

        lead.qualification = qualification.model_dump()
        log_activity(
            db,
            lead.id,
            "qualified",
            {
                "model": model_version,
                "prompt_version": prompt_version,
                "fields": sanitize_qualification_for_log(
                    qualification.model_dump()
                ),
            },
        )

        score = score_lead(qualification, lead.message)
        lead.temperature = score.temperature.value
        lead.score = score.score
        lead.reason = score.reason
        lead.confidence = score.confidence
        transition(lead, "Scored")
        db.commit()

        log_activity(db, lead.id, "scored", score.model_dump())

        sensitive = detect_sensitive(lead.message)
        low_confidence = score.confidence < settings.low_confidence_threshold

        if sensitive or low_confidence:
            lead.owner = "Human Review Queue"
            transition(lead, "Handed Over")
            msg = "Routed to human review due to sensitive content or low confidence"
            log_activity(
                db,
                lead.id,
                "human_handover",
                {
                    "owner": lead.owner,
                    "sensitive": sensitive,
                    "low_confidence": low_confidence,
                    "confidence": score.confidence,
                    "suggested_clarifying_question": qualification.clarifying_question,
                },
            )
        elif score.temperature.value == "Hot":
            msg = "Hot lead: consultation booking conversation queued (simulated)"
            payload = _build_outbound_payload(
                lead, qualification, score, "consultation_booking"
            )
            _send_simulated_followup(db, lead, payload)
        elif score.temperature.value == "Warm":
            msg = "Warm lead: personalised follow-up queued (simulated)"
            payload = _build_outbound_payload(
                lead, qualification, score, "personalised_followup"
            )
            _send_simulated_followup(db, lead, payload)
        else:
            msg = "Cold lead: parked in low-touch nurture; no immediate follow-up"
            log_activity(
                db,
                lead.id,
                "parked",
                {
                    "reason": score.reason,
                    "missing_fields": qualification.missing_fields,
                },
            )

        db.commit()
        return lead, False, msg

    except Exception as exc:
        db.rollback()
        log_error(db, lead.id, "workflow", str(exc))
        lead = db.query(Lead).filter(Lead.id == lead.id).first()
        if lead and lead.status not in ("Opted-out", "Closed"):
            lead.owner = "Human Review Queue"
            if "Handed Over" in ALLOWED_TRANSITIONS.get(lead.status, set()):
                lead.status = "Handed Over"
            db.commit()
        return lead, False, f"Workflow fallback: sent to human review ({type(exc).__name__})"


def _send_simulated_followup(db: Session, lead: Lead, payload: dict):
    if lead.opted_out or lead.status == "Opted-out":
        return
    if lead.automated_message_count >= settings.max_automated_messages_per_lead:
        log_activity(
            db,
            lead.id,
            "message_suppressed_cap",
            {
                "automated_message_count": lead.automated_message_count,
                "max_allowed": settings.max_automated_messages_per_lead,
            },
        )
        return
    # Delivery is simulated and logged; no external message is sent.
    lead.automated_message_count += 1
    transition(lead, "Follow-up Sent")
    log_activity(db, lead.id, "message_simulated", payload)


def _mask(message: str) -> str:
    return mask_message_preview(message)
