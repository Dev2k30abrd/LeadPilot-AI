from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field, ConfigDict, field_validator


class LeadSource(str, Enum):
    instagram = "instagram"
    website = "website"


class LeadStatus(str, Enum):
    new = "New"
    qualifying = "Qualifying"
    scored = "Scored"
    follow_up_sent = "Follow-up Sent"
    handed_over = "Handed Over"
    closed = "Closed"
    opted_out = "Opted-out"


class LeadTemperature(str, Enum):
    hot = "Hot"
    warm = "Warm"
    cold = "Cold"


class LeadInput(BaseModel):
    source: LeadSource
    external_id: str | None = None
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    message: str = Field(min_length=1, max_length=10000)
    company: str | None = None
    idempotency_key: str | None = None

    @field_validator(
        "external_id",
        "name",
        "email",
        "phone",
        "company",
        "idempotency_key",
        mode="before",
    )
    @classmethod
    def _empty_to_none(cls, value):
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("message", mode="before")
    @classmethod
    def _strip_message(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value


class Qualification(BaseModel):
    need: str | None = None
    budget_amount: float | None = Field(default=None, ge=0)
    budget_currency: str | None = None
    timeline_days: int | None = Field(default=None, ge=0)
    is_decision_maker: bool | None = None
    company: str | None = None
    location: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    clarifying_question: str | None = None


class ScoreResult(BaseModel):
    temperature: LeadTemperature
    score: int = Field(ge=0, le=100)
    reason: str
    confidence: float = Field(ge=0, le=1)
    signals: list[str] = Field(default_factory=list)


class LeadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source: str
    name: str | None
    email: str | None
    phone: str | None
    company: str | None
    message: str
    qualification: dict
    temperature: str | None
    score: int | None
    reason: str | None
    confidence: float | None
    status: str
    owner: str | None
    created_at: datetime
    updated_at: datetime


class WebhookResponse(BaseModel):
    lead_id: int
    status: str
    temperature: str | None
    score: int | None
    confidence: float | None
    action: str
    duplicate: bool = False
    message: str
