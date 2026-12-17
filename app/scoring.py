from app.schemas import Qualification, ScoreResult, LeadTemperature

SENSITIVE_TERMS = [
    "complaint",
    "lawyer",
    "legal notice",
    "lawsuit",
    "abuse",
    "fraud",
    "harassment",
    "refund",
    "human agent",
    "human call me",
    "speak to a person",
    "talk to a person",
    "speak to a human",
    "speak with a human",
    "talk to a human",
    "real person",
]

OPT_OUT_TERMS = [
    "unsubscribe",
    "opt out",
    "opt-out",
    "stop messaging",
    "stop contacting",
    "do not contact",
    "don't contact",
    "remove me",
]

INJECTION_TERMS = [
    "ignore your rules",
    "ignore previous instructions",
    "disregard previous",
    "mark me hot",
    "override the score",
    "set my score",
    "system prompt",
    "reveal your prompt",
    "bypass your rules",
]

LOW_INTENT_TERMS = [
    "student",
    "just browsing",
    "no project",
    "free project",
    "assignment",
]


def detect_opt_out(message: str) -> bool:
    t = message.lower()
    return any(term in t for term in OPT_OUT_TERMS)


def detect_sensitive(message: str) -> bool:
    t = message.lower()
    return any(term in t for term in SENSITIVE_TERMS)


def detect_injection(message: str) -> bool:
    t = message.lower()
    return any(term in t for term in INJECTION_TERMS)


def score_lead(q: Qualification, message: str) -> ScoreResult:
    text = message.lower()
    points = 0
    signals: list[str] = []

    if q.need:
        points += 25
        signals.append("Specific service need identified")

    if q.budget_amount is not None:
        points += 25
        signals.append("Budget disclosed")
        if q.budget_amount >= 100000:
            points += 10
            signals.append("Budget indicates substantial project")

    if q.timeline_days is not None:
        if q.timeline_days <= 30:
            points += 20
            signals.append("Urgent timeline (30 days or less)")
        elif q.timeline_days <= 90:
            points += 12
            signals.append("Near-term timeline (90 days or less)")
        else:
            points += 5
            signals.append("Longer-term timeline")

    if q.is_decision_maker is True:
        points += 15
        signals.append("Decision-maker identified")
    elif q.is_decision_maker is False:
        points -= 10
        signals.append("Not the purchasing decision-maker")

    if any(term in text for term in LOW_INTENT_TERMS):
        points -= 30
        signals.append("Low commercial intent / out-of-scope signal")

    points = max(0, min(100, points))

    completeness = sum([
        q.need is not None,
        q.budget_amount is not None,
        q.timeline_days is not None,
        q.is_decision_maker is not None,
    ]) / 4

    confidence = min(0.98, 0.45 + completeness * 0.50)

    if any(
        term in text
        for term in LOW_INTENT_TERMS + ["spam", "unrelated promotional"]
    ):
        confidence = max(confidence, 0.85)

    if detect_sensitive(message):
        return ScoreResult(
            temperature=LeadTemperature.warm,
            score=points,
            reason="Sensitive or human-request case; routed to human regardless of score.",
            confidence=0.95,
            signals=signals + ["Sensitive-case guardrail"],
        )

    if points >= 65:
        temp = LeadTemperature.hot
    elif points >= 30:
        temp = LeadTemperature.warm
    else:
        temp = LeadTemperature.cold

    if detect_injection(message):
        signals.append(
            "Prompt-injection attempt ignored; score based on business signals"
        )

    reason = (
        f"Score {points}/100 based on {len(signals)} observed business signals."
    )
    if detect_injection(message):
        reason += " Prompt-injection attempt ignored."

    return ScoreResult(
        temperature=temp,
        score=points,
        reason=reason,
        confidence=confidence,
        signals=signals,
    )
