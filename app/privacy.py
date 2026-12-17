import os
import re
from typing import Any

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\d\s\-()]{6,}\d)(?!\d)")


def mask_email(email: str | None) -> str | None:
    if not email:
        return None
    email = email.strip()
    if "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    prefix = local[0] if local else "*"
    return f"{prefix}***@{domain}"


def mask_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) <= 4:
        return "*" * max(3, len(digits))
    return ("*" * (len(digits) - 4)) + digits[-4:]


def redact_pii_text(text: str, max_len: int = 200) -> str:
    if not text:
        return ""
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    cleaned = _PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    return cleaned[:max_len]


def mask_message_preview(message: str) -> str:
    redacted = redact_pii_text(message, max_len=120)
    if len(redacted) <= 3:
        return "***"
    return redacted[:3] + "***"


def sanitize_qualification_for_log(qual: dict[str, Any]) -> dict[str, Any]:
    sanitized = dict(qual)
    if sanitized.get("need"):
        sanitized["need"] = redact_pii_text(str(sanitized["need"]), max_len=200)
    if sanitized.get("clarifying_question"):
        sanitized["clarifying_question"] = redact_pii_text(
            str(sanitized["clarifying_question"]), max_len=200
        )
    if "contact_email" in sanitized:
        sanitized["contact_email"] = mask_email(sanitized.get("contact_email"))
    if "contact_phone" in sanitized:
        sanitized["contact_phone"] = mask_phone(sanitized.get("contact_phone"))
    return sanitized


def sanitize_error_message(error: str, max_len: int = 500) -> str:
    message = str(error or "")
    for env_key in ("OPENROUTER_API_KEY", "GEMINI_API_KEY"):
        secret = os.getenv(env_key)
        if secret:
            message = message.replace(secret, "[REDACTED_KEY]")
    return redact_pii_text(message, max_len=max_len)
