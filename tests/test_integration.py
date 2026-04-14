"""Integration smoke tests for Idea Validator V1.

These tests require a real PostgreSQL database and a real Anthropic API key.
They are skipped automatically when DATABASE_URL or ANTHROPIC_API_KEY is not
set in the environment.

Run them explicitly once the DB is provisioned and migrated:
    pytest -m integration

Or run everything including integration:
    DATABASE_URL=<url> ANTHROPIC_API_KEY=<key> pytest
"""
import os
import uuid

import pytest
from fastapi.testclient import TestClient

# Skip the entire module when the required env vars are absent
_has_db = bool(os.getenv("DATABASE_URL"))
_has_key = bool(os.getenv("ANTHROPIC_API_KEY"))
pytestmark = pytest.mark.skipif(
    not (_has_db and _has_key),
    reason="DATABASE_URL and ANTHROPIC_API_KEY must be set to run integration tests",
)


@pytest.fixture(scope="module")
def client():
    from app.api.main import app
    with TestClient(app) as c:
        yield c


# ============================================================
# Smoke test: full happy-path pipeline
# ============================================================

def test_create_idea_returns_201(client):
    resp = client.post(
        "/ideas",
        json={
            "title": "Integration test idea",
            "raw_description": "A simple test idea for smoke testing the pipeline.",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "new"
    assert "id" in data


def test_get_idea_returns_200(client):
    # Create first
    resp = client.post(
        "/ideas",
        json={"title": "Get test", "raw_description": "desc"},
    )
    idea_id = resp.json()["id"]

    resp = client.get(f"/ideas/{idea_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == idea_id


def test_get_idea_not_found_returns_404(client):
    resp = client.get(f"/ideas/{uuid.uuid4()}")
    assert resp.status_code == 404


def test_full_pipeline_smoke(client):
    """Create an idea, validate it, and check that assets are produced.

    This test makes real Claude API calls and may take 30–90 seconds.
    """
    # 1. Create idea
    resp = client.post(
        "/ideas",
        json={
            "title": "Freelance invoice tracker",
            "raw_description": (
                "A simple tool that helps freelancers track unpaid invoices "
                "and send automated reminders."
            ),
        },
    )
    assert resp.status_code == 201
    idea_id = resp.json()["id"]

    # 2. Trigger validation (synchronous — waits for all stages)
    resp = client.post(f"/ideas/{idea_id}/validate")
    assert resp.status_code == 200, resp.text
    assert "asset" in resp.json()["message"]

    # 3. Idea status should be ready_for_review
    resp = client.get(f"/ideas/{idea_id}")
    assert resp.json()["status"] == "ready_for_review"

    # 4. Research was persisted
    resp = client.get(f"/ideas/{idea_id}/research")
    assert resp.status_code == 200
    research = resp.json()
    assert research["audience"]
    assert len(research["pain_points"]) > 0

    # 5. Offer was persisted
    resp = client.get(f"/ideas/{idea_id}/offers")
    assert resp.status_code == 200
    offers = resp.json()
    assert len(offers) == 1
    assert offers[0]["headline"]

    # 6. Assets were persisted
    resp = client.get(f"/ideas/{idea_id}/assets")
    assert resp.status_code == 200
    assets = resp.json()
    assert len(assets) >= 4  # at minimum: 1 landing page + some others
    asset_types = {a["asset_type"] for a in assets}
    assert "landing_page" in asset_types

    # 7. Pending reviews exist
    resp = client.get("/reviews/pending")
    pending = resp.json()
    idea_review_ids = [
        r["id"] for r in pending
        # reviews don't directly expose idea_id; just check count is nonzero
    ]
    assert len(pending) >= len(assets)

    # 8. Approve the first review
    first_review_id = pending[0]["id"]
    resp = client.post(
        f"/reviews/{first_review_id}/approve",
        json={"reviewer_notes": "looks good"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"

    # 9. Reject the second review (if available)
    if len(pending) >= 2:
        second_review_id = pending[1]["id"]
        resp = client.post(
            f"/reviews/{second_review_id}/reject",
            json={"reviewer_notes": "too generic"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"
