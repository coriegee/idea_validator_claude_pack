"""Unit tests for the review workflow and orchestrator.

All DB interactions are mocked — no real database required.
"""
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

import pytest

from app.workflow import review as review_workflow
from app.workflow.orchestrator import ValidationResult, validate_idea


# ============================================================
# Shared helpers
# ============================================================

_NOW = datetime.now(timezone.utc)


def _mock_db():
    return MagicMock()


def _pending_review(asset_id=None):
    return SimpleNamespace(
        id=uuid.uuid4(),
        asset_id=asset_id or uuid.uuid4(),
        status="pending",
        reviewer_notes=None,
        decided_at=None,
        created_at=_NOW,
        updated_at=_NOW,
    )


def _asset(status="pending"):
    return SimpleNamespace(id=uuid.uuid4(), status=status)


def _idea(status="new"):
    return SimpleNamespace(id=uuid.uuid4(), title="idea", status=status)


# ============================================================
# Review workflow — get_pending_reviews
# ============================================================

def test_get_pending_reviews_returns_list():
    db = _mock_db()
    r1 = _pending_review()
    r2 = _pending_review()
    db.execute.return_value.scalars.return_value.all.return_value = [r1, r2]
    result = review_workflow.get_pending_reviews(db)
    assert result == [r1, r2]


def test_get_pending_reviews_empty():
    db = _mock_db()
    db.execute.return_value.scalars.return_value.all.return_value = []
    result = review_workflow.get_pending_reviews(db)
    assert result == []


# ============================================================
# Review workflow — approve_review
# ============================================================

def test_approve_review_happy_path():
    db = _mock_db()
    asset = _asset()
    review = _pending_review(asset_id=asset.id)

    def db_get(model, pk):
        from app.models.orm import HumanReview, Asset
        if model is HumanReview:
            return review
        if model is Asset:
            return asset
        return None

    db.get.side_effect = db_get
    db.refresh.side_effect = lambda obj: None

    result = review_workflow.approve_review(review.id, db, notes="looks good")

    assert review.status == "approved"
    assert review.reviewer_notes == "looks good"
    assert review.decided_at is not None
    assert asset.status == "approved"
    db.commit.assert_called_once()
    assert result is review


def test_approve_review_not_found():
    db = _mock_db()
    db.get.return_value = None
    with pytest.raises(ValueError, match="not found"):
        review_workflow.approve_review(uuid.uuid4(), db)


def test_approve_review_already_decided():
    db = _mock_db()
    review = _pending_review()
    review.status = "approved"  # already decided

    from app.models.orm import HumanReview
    db.get.side_effect = lambda model, pk: review if model is HumanReview else None

    with pytest.raises(ValueError, match="cannot be decided"):
        review_workflow.approve_review(review.id, db)


def test_approve_review_sets_decided_at():
    db = _mock_db()
    asset = _asset()
    review = _pending_review(asset_id=asset.id)

    from app.models.orm import HumanReview, Asset
    db.get.side_effect = lambda model, pk: review if model is HumanReview else asset
    db.refresh.side_effect = lambda obj: None

    review_workflow.approve_review(review.id, db)
    assert review.decided_at is not None


# ============================================================
# Review workflow — reject_review
# ============================================================

def test_reject_review_happy_path():
    db = _mock_db()
    asset = _asset()
    review = _pending_review(asset_id=asset.id)

    from app.models.orm import HumanReview, Asset
    db.get.side_effect = lambda model, pk: review if model is HumanReview else asset
    db.refresh.side_effect = lambda obj: None

    result = review_workflow.reject_review(review.id, db, notes="not good")

    assert review.status == "rejected"
    assert review.reviewer_notes == "not good"
    assert asset.status == "rejected"
    db.commit.assert_called_once()
    assert result is review


def test_reject_review_not_found():
    db = _mock_db()
    db.get.return_value = None
    with pytest.raises(ValueError, match="not found"):
        review_workflow.reject_review(uuid.uuid4(), db)


def test_reject_review_already_decided():
    db = _mock_db()
    review = _pending_review()
    review.status = "rejected"

    from app.models.orm import HumanReview
    db.get.side_effect = lambda model, pk: review if model is HumanReview else None

    with pytest.raises(ValueError, match="cannot be decided"):
        review_workflow.reject_review(review.id, db)


def test_decide_without_asset_does_not_raise():
    """If the asset row is missing, the review is still updated (with a warning)."""
    db = _mock_db()
    review = _pending_review()

    from app.models.orm import HumanReview
    # HumanReview found; Asset not found (returns None for anything else)
    db.get.side_effect = lambda model, pk: review if model is HumanReview else None
    db.refresh.side_effect = lambda obj: None

    # Should not raise even if asset is missing
    review_workflow.approve_review(review.id, db)
    assert review.status == "approved"


# ============================================================
# Orchestrator — validate_idea
# ============================================================

def _make_stages(research_result, offer_result, assets_result):
    """Return patches for all three stages."""
    return (
        patch("app.workflow.orchestrator.research_stage.run", return_value=research_result),
        patch("app.workflow.orchestrator.offer_stage.run", return_value=offer_result),
        patch("app.workflow.orchestrator.asset_stage.run", return_value=assets_result),
    )


def test_validate_idea_happy_path():
    db = _mock_db()
    idea = _idea(status="new")
    research = SimpleNamespace(id=uuid.uuid4())
    offer = SimpleNamespace(id=uuid.uuid4())
    assets = [SimpleNamespace(id=uuid.uuid4()) for _ in range(3)]

    db.get.return_value = idea

    p_r, p_o, p_a = _make_stages(research, offer, assets)
    with p_r as mr, p_o as mo, p_a as ma:
        result = validate_idea(idea.id, db)

    # Stages called in correct order with correct arguments
    mr.assert_called_once_with(idea, db)
    mo.assert_called_once_with(idea, research, db)
    ma.assert_called_once_with(idea, research, offer, db)

    # Final status set
    assert idea.status == "ready_for_review"
    db.commit.assert_called()

    # Returns correct dataclass
    assert isinstance(result, ValidationResult)
    assert result.idea is idea
    assert result.research is research
    assert result.offer is offer
    assert result.assets is assets


def test_validate_idea_not_found():
    db = _mock_db()
    db.get.return_value = None
    with pytest.raises(ValueError, match="not found"):
        validate_idea(uuid.uuid4(), db)


@pytest.mark.parametrize("bad_status", [
    "researching", "generating_offer", "generating_assets",
    "ready_for_review", "failed", "archived",
])
def test_validate_idea_wrong_status(bad_status):
    db = _mock_db()
    idea = _idea(status=bad_status)
    db.get.return_value = idea
    with pytest.raises(ValueError, match="expected 'new'"):
        validate_idea(idea.id, db)


def test_validate_idea_stage_failure_propagates():
    db = _mock_db()
    idea = _idea(status="new")
    db.get.return_value = idea

    with patch(
        "app.workflow.orchestrator.research_stage.run",
        side_effect=RuntimeError("Claude failed"),
    ):
        with pytest.raises(RuntimeError, match="Claude failed"):
            validate_idea(idea.id, db)

    # orchestrator does NOT set failed — the stage already did
    # so idea.status is whatever the mock stage left it as
    # (this test just ensures the exception propagates)


def test_validation_result_is_dataclass():
    """ValidationResult fields are accessible by name."""
    idea = _idea()
    r = ValidationResult(
        idea=idea,
        research=SimpleNamespace(),
        offer=SimpleNamespace(),
        assets=[],
    )
    assert r.idea is idea
    assert r.assets == []
