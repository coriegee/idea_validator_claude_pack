"""Unit tests for Task 13 API routes.

All tests use unittest.mock to replace the DB session and workflow functions.
No real database or Anthropic API key is required.
"""
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.core.database import get_db

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_NOW = datetime.now(timezone.utc)


def _idea(**kw):
    defaults = dict(
        id=uuid.uuid4(),
        title="Test idea",
        raw_description="desc",
        source="manual",
        status="new",
        created_at=_NOW,
        updated_at=_NOW,
    )
    defaults.update(kw)
    return SimpleNamespace(**defaults)


def _research(idea_id):
    return SimpleNamespace(
        id=uuid.uuid4(),
        idea_id=idea_id,
        audience="founders",
        pain_points=["pain1"],
        alternatives=["alt1"],
        buying_triggers=["trigger1"],
        risks=["risk1"],
        evidence_summary="summary",
        created_at=_NOW,
    )


def _offer(idea_id):
    return SimpleNamespace(
        id=uuid.uuid4(),
        idea_id=idea_id,
        research_id=None,
        audience_segment="founders",
        pain_point="pain",
        offer_type="audit",
        headline="headline",
        subheadline=None,
        cta="Buy now",
        price_gbp=None,
        manual_delivery_plan="do it",
        status="draft",
        created_at=_NOW,
        updated_at=_NOW,
    )


def _asset(idea_id):
    return SimpleNamespace(
        id=uuid.uuid4(),
        idea_id=idea_id,
        offer_id=None,
        asset_type="landing_page",
        content={"headline": "h"},
        status="pending",
        created_at=_NOW,
        updated_at=_NOW,
    )


def _review(asset_id):
    return SimpleNamespace(
        id=uuid.uuid4(),
        asset_id=asset_id,
        reviewer_notes=None,
        status="pending",
        decided_at=None,
        created_at=_NOW,
        updated_at=_NOW,
    )


def _mock_db():
    return MagicMock()


# ---------------------------------------------------------------------------
# Fixture: override the get_db dependency with a mock session factory
# ---------------------------------------------------------------------------

@pytest.fixture()
def client():
    """TestClient with get_db dependency overridden by a fresh MagicMock."""
    mock_db = _mock_db()

    def _override():
        yield mock_db

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c, mock_db
    app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# GET /ideas (list)
# ---------------------------------------------------------------------------

def test_list_ideas(client):
    c, db = client
    idea1 = _idea(title="First idea")
    idea2 = _idea(title="Second idea")
    db.execute.return_value.scalars.return_value.all.return_value = [idea1, idea2]
    resp = c.get("/ideas")
    assert resp.status_code == 200
    titles = [i["title"] for i in resp.json()]
    assert "First idea" in titles
    assert "Second idea" in titles


def test_list_ideas_empty(client):
    c, db = client
    db.execute.return_value.scalars.return_value.all.return_value = []
    resp = c.get("/ideas")
    assert resp.status_code == 200
    assert resp.json() == []


# ---------------------------------------------------------------------------
# GET / (UI)
# ---------------------------------------------------------------------------

def test_ui_route_returns_html(client):
    c, _ = client
    resp = c.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "Idea Validator" in resp.text


# ---------------------------------------------------------------------------
# POST /ideas
# ---------------------------------------------------------------------------

def test_create_idea(client):
    c, db = client
    idea = _idea()
    db.refresh.side_effect = lambda obj: None  # no-op
    db.add.return_value = None
    db.commit.return_value = None

    # After commit+refresh the ORM object is returned; simulate by patching
    # the Idea constructor result via mocking the add call.
    # Simplest: just make db.add store the object so refresh can return it.
    added = []
    db.add.side_effect = lambda obj: added.append(obj)

    # We need the route to get an Idea back; patch the Idea class
    with patch("app.api.main.Idea") as MockIdea:
        MockIdea.return_value = idea
        resp = c.post("/ideas", json={"title": "Test idea", "raw_description": "desc"})

    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "Test idea"
    assert data["status"] == "new"


# ---------------------------------------------------------------------------
# GET /ideas/{idea_id}
# ---------------------------------------------------------------------------

def test_get_idea_found(client):
    c, db = client
    idea = _idea()
    db.get.return_value = idea
    resp = c.get(f"/ideas/{idea.id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == str(idea.id)


def test_get_idea_not_found(client):
    c, db = client
    db.get.return_value = None
    resp = c.get(f"/ideas/{uuid.uuid4()}")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /ideas/{idea_id}/validate
# ---------------------------------------------------------------------------

def test_trigger_validate_success(client):
    c, db = client
    idea = _idea()
    fake_result = SimpleNamespace(assets=[_asset(idea.id), _asset(idea.id)])

    with patch("app.api.main.validate_idea", return_value=fake_result):
        resp = c.post(f"/ideas/{idea.id}/validate")

    assert resp.status_code == 200
    assert "2 asset(s)" in resp.json()["message"]


def test_trigger_validate_bad_status(client):
    c, db = client
    with patch("app.api.main.validate_idea", side_effect=ValueError("already validated")):
        resp = c.post(f"/ideas/{uuid.uuid4()}/validate")
    assert resp.status_code == 400
    assert "already validated" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# GET /ideas/{idea_id}/research
# ---------------------------------------------------------------------------

def test_get_research_found(client):
    c, db = client
    idea = _idea()
    r = _research(idea.id)
    db.execute.return_value.scalars.return_value.first.return_value = r
    resp = c.get(f"/ideas/{idea.id}/research")
    assert resp.status_code == 200
    assert resp.json()["audience"] == "founders"


def test_get_research_not_found(client):
    c, db = client
    db.execute.return_value.scalars.return_value.first.return_value = None
    resp = c.get(f"/ideas/{uuid.uuid4()}/research")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# GET /ideas/{idea_id}/offers
# ---------------------------------------------------------------------------

def test_get_offers(client):
    c, db = client
    idea = _idea()
    offer = _offer(idea.id)
    db.execute.return_value.scalars.return_value.all.return_value = [offer]
    resp = c.get(f"/ideas/{idea.id}/offers")
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["headline"] == "headline"


def test_get_offers_empty(client):
    c, db = client
    db.execute.return_value.scalars.return_value.all.return_value = []
    resp = c.get(f"/ideas/{uuid.uuid4()}/offers")
    assert resp.status_code == 200
    assert resp.json() == []


# ---------------------------------------------------------------------------
# GET /ideas/{idea_id}/assets
# ---------------------------------------------------------------------------

def test_get_assets(client):
    c, db = client
    idea = _idea()
    asset = _asset(idea.id)
    db.execute.return_value.scalars.return_value.all.return_value = [asset]
    resp = c.get(f"/ideas/{idea.id}/assets")
    assert resp.status_code == 200
    assert resp.json()[0]["asset_type"] == "landing_page"


# ---------------------------------------------------------------------------
# GET /reviews/pending
# ---------------------------------------------------------------------------

def test_list_pending_reviews(client):
    c, db = client
    asset = _asset(uuid.uuid4())
    review = _review(asset.id)
    with patch("app.api.main.review_workflow.get_pending_reviews", return_value=[review]):
        resp = c.get("/reviews/pending")
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["status"] == "pending"


# ---------------------------------------------------------------------------
# POST /reviews/{review_id}/approve
# ---------------------------------------------------------------------------

def test_approve_review(client):
    c, db = client
    asset = _asset(uuid.uuid4())
    review = _review(asset.id)
    approved = SimpleNamespace(**{**review.__dict__, "status": "approved"})
    with patch("app.api.main.review_workflow.approve_review", return_value=approved):
        resp = c.post(f"/reviews/{review.id}/approve", json={})
    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"


def test_approve_review_already_decided(client):
    c, db = client
    with patch(
        "app.api.main.review_workflow.approve_review",
        side_effect=ValueError("already decided"),
    ):
        resp = c.post(f"/reviews/{uuid.uuid4()}/approve", json={})
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# POST /reviews/{review_id}/reject
# ---------------------------------------------------------------------------

def test_reject_review(client):
    c, db = client
    asset = _asset(uuid.uuid4())
    review = _review(asset.id)
    rejected = SimpleNamespace(**{**review.__dict__, "status": "rejected"})
    with patch("app.api.main.review_workflow.reject_review", return_value=rejected):
        resp = c.post(
            f"/reviews/{review.id}/reject",
            json={"reviewer_notes": "not good enough"},
        )
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"
