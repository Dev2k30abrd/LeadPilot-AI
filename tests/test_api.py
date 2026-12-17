from fastapi.testclient import TestClient
import pytest

from app.config import settings
from app.database import Base, engine
from app.main import app, rate_limiter


@pytest.fixture
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    rate_limiter.reset()
    with TestClient(app) as test_client:
        yield test_client
    rate_limiter.reset()


def test_health_and_lead_lifecycle_endpoints(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    resp = client.post(
        "/webhooks/leads",
        json={
            "source": "instagram",
            "name": "Maya Iyer",
            "email": "maya@example.com",
            "phone": "9000000004",
            "company": "Iyer HealthTech",
            "message": "I am the founder and decision maker. We require an AI document processing app, budget ₹125000, ready in 30 days.",
            "idempotency_key": "api-test-1",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["temperature"] == "Hot"
    assert data["status"] == "Follow-up Sent"
    assert data["action"] == "follow_up"
    assert data["duplicate"] is False

    leads = client.get("/leads")
    assert leads.status_code == 200
    assert len(leads.json()) == 1

    detail = client.get(f"/leads/{data['lead_id']}")
    assert detail.status_code == 200
    assert detail.json()["lead"]["id"] == data["lead_id"]
    assert len(detail.json()["activity_history"]) >= 4

    missing = client.get("/leads/99999")
    assert missing.status_code == 404

    errors = client.get("/errors")
    assert errors.status_code == 200
    assert errors.json() == []


def test_validation_rejects_empty_message_or_bad_source(client):
    empty_msg = client.post(
        "/webhooks/leads",
        json={"source": "website", "message": "   "},
    )
    assert empty_msg.status_code == 422

    bad_src = client.post(
        "/webhooks/leads",
        json={"source": "fax", "message": "Need chatbot"},
    )
    assert bad_src.status_code == 422


def test_rate_limit_enforced_with_429(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_max_requests", 2)
    monkeypatch.setattr(settings, "rate_limit_window_seconds", 60)

    for idx in range(2):
        res = client.post(
            "/webhooks/leads",
            json={
                "source": "website",
                "email": f"rl{idx}@example.com",
                "message": "Just browsing",
            },
        )
        assert res.status_code == 200

    blocked = client.post(
        "/webhooks/leads",
        json={
            "source": "website",
            "email": "rl2@example.com",
            "message": "Just browsing",
        },
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
