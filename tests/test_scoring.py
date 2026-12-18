from app.schemas import LeadTemperature, Qualification
from app.scoring import score_lead


def test_scoring_exact_boundaries_30_and_65_and_clamps():
    # 25 (need) -> Cold (< 30)
    cold = score_lead(Qualification(need="AI chatbot"), "Need an AI chatbot")
    assert cold.score == 25
    assert cold.temperature == LeadTemperature.cold

    # 25 (need) + 5 (timeline > 90) = 30 -> Warm (>= 30)
    warm_min = score_lead(
        Qualification(need="AI chatbot", timeline_days=120),
        "Need an AI chatbot in 120 days",
    )
    assert warm_min.score == 30
    assert warm_min.temperature == LeadTemperature.warm

    # 25 (need) + 25 (budget < 100k) + 12 (timeline 31..90) = 62 -> Warm (< 65)
    warm_max = score_lead(
        Qualification(need="AI chatbot", budget_amount=50000, timeline_days=60),
        "Need an AI chatbot, budget 50000, 60 days",
    )
    assert warm_max.score == 62
    assert warm_max.temperature == LeadTemperature.warm

    # 25 (need) + 25 (budget) + 10 (>= 100k) + 5 (timeline > 90) = 65 -> Hot (>= 65)
    hot_min = score_lead(
        Qualification(need="AI chatbot", budget_amount=100000, timeline_days=120),
        "Need an AI chatbot, budget 100000, 120 days",
    )
    assert hot_min.score == 65
    assert hot_min.temperature == LeadTemperature.hot

    # Negative signals clamp at 0
    clamped_low = score_lead(
        Qualification(need=None, is_decision_maker=False),
        "I am a student looking for a free project",
    )
    assert clamped_low.score == 0
    assert clamped_low.temperature == LeadTemperature.cold


def test_confidence_scales_with_completeness_and_low_intent_override():
    c0 = score_lead(Qualification(), "Hello")
    assert c0.confidence == 0.45

    c1 = score_lead(Qualification(need="AI app"), "Need AI app")
    assert c1.confidence == 0.575

    c2 = score_lead(Qualification(need="AI app", timeline_days=45), "Need AI app in 45 days")
    assert c2.confidence == 0.70

    c4 = score_lead(
        Qualification(
            need="AI app",
            budget_amount=200000,
            timeline_days=20,
            is_decision_maker=True,
        ),
        "Founder, need AI app, budget 200000, 20 days",
    )
    assert c4.confidence == 0.95

    spam = score_lead(Qualification(), "Win a prize now unrelated promotional")
    assert spam.confidence == 0.85
    assert spam.temperature == LeadTemperature.cold
