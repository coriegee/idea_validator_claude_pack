"""Unit tests for the three pipeline stages.

All external dependencies (call_claude, load_system, load_task, load_schema,
DB session) are mocked — no real API key or database required.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

import pytest

from app.stages import asset as asset_stage
from app.stages import offer as offer_stage
from app.stages import research as research_stage
from app.stages.asset import _explode


# ============================================================
# Shared fixtures
# ============================================================

def _idea(**kw):
    defaults = dict(id=uuid.uuid4(), title="My idea", raw_description="desc", status="new")
    defaults.update(kw)
    ns = SimpleNamespace(**defaults)
    return ns


def _research(**kw):
    defaults = dict(
        id=uuid.uuid4(),
        audience="founders",
        pain_points=["pain1", "pain2"],
        alternatives=["alt1"],
        buying_triggers=["trigger1"],
        risks=["risk1"],
        evidence_summary="some evidence",
    )
    defaults.update(kw)
    return SimpleNamespace(**defaults)


def _offer(**kw):
    defaults = dict(
        id=uuid.uuid4(),
        audience_segment="founders",
        pain_point="pain1",
        offer_type="audit",
        headline="Get clarity fast",
        subheadline=None,
        cta="Book now",
        price_gbp=None,
        manual_delivery_plan="do the work",
    )
    defaults.update(kw)
    return SimpleNamespace(**defaults)


def _mock_db():
    db = MagicMock()
    db.refresh.side_effect = lambda obj: None
    return db


# ============================================================
# Research stage
# ============================================================

RESEARCH_OUTPUT = {
    "audience": "solo founders",
    "pain_points": ["pain A", "pain B"],
    "alternatives": ["alt X"],
    "buying_triggers": ["trigger Y"],
    "risks": ["risk Z"],
    "evidence_summary": "market is big",
}


@patch("app.stages.research.load_schema", return_value={})
@patch("app.stages.research.load_task", return_value="prompt {idea}")
@patch("app.stages.research.load_system", return_value="sys")
@patch("app.stages.research.call_claude", return_value=RESEARCH_OUTPUT)
def test_research_run_happy_path(mock_claude, mock_sys, mock_task, mock_schema):
    idea = _idea()
    db = _mock_db()

    result = research_stage.run(idea, db)

    # Status was set to researching before the Claude call
    assert idea.status == "researching"

    # Claude was called once
    mock_claude.assert_called_once()

    # IdeaResearch was added and committed
    db.add.assert_called_once()
    assert db.commit.call_count >= 2  # once for status, once for persist

    # Fields mapped correctly
    added_obj = db.add.call_args[0][0]
    assert added_obj.audience == "solo founders"
    assert added_obj.pain_points == ["pain A", "pain B"]
    assert added_obj.evidence_summary == "market is big"
    assert added_obj.idea_id == idea.id

    # Returns the added object
    assert result is added_obj


@patch("app.stages.research.load_schema", return_value={})
@patch("app.stages.research.load_task", return_value="prompt {idea}")
@patch("app.stages.research.load_system", return_value="sys")
@patch("app.stages.research.call_claude", side_effect=RuntimeError("API down"))
def test_research_run_failure_marks_failed(mock_claude, *_):
    idea = _idea()
    db = _mock_db()

    with pytest.raises(RuntimeError, match="API down"):
        research_stage.run(idea, db)

    assert idea.status == "failed"


# ============================================================
# Offer stage — _format_research helper
# ============================================================

def test_format_research_includes_all_sections():
    research = _research()
    text = offer_stage._format_research(research)
    assert "Audience: founders" in text
    assert "Pain points:" in text
    assert "- pain1" in text
    assert "Buying triggers:" in text
    assert "Evidence summary:" in text
    assert research.evidence_summary in text


# ============================================================
# Offer stage — run()
# ============================================================

OFFER_OUTPUT = {
    "audience_segment": "solo founders",
    "pain_point": "no clarity",
    "offer_type": "audit",
    "headline": "Get your roadmap",
    "subheadline": "In one session",
    "cta": "Book now",
    "price_gbp": 150,
    "manual_delivery_plan": "2-hour call",
}


@patch("app.stages.offer.load_schema", return_value={})
@patch("app.stages.offer.load_task", return_value="prompt {idea} {research}")
@patch("app.stages.offer.load_system", return_value="sys")
@patch("app.stages.offer.call_claude", return_value=OFFER_OUTPUT)
def test_offer_run_happy_path(mock_claude, *_):
    idea = _idea()
    research = _research()
    db = _mock_db()

    result = offer_stage.run(idea, research, db)

    assert idea.status == "generating_offer"
    mock_claude.assert_called_once()
    db.add.assert_called_once()

    added_obj = db.add.call_args[0][0]
    assert added_obj.headline == "Get your roadmap"
    assert added_obj.subheadline == "In one session"
    assert added_obj.price_gbp == 150
    assert added_obj.idea_id == idea.id
    assert added_obj.research_id == research.id
    assert result is added_obj


OFFER_OUTPUT_NO_OPTIONALS = {
    "audience_segment": "founders",
    "pain_point": "pain",
    "offer_type": "audit",
    "headline": "headline",
    "cta": "go",
    "manual_delivery_plan": "deliver",
}


@patch("app.stages.offer.load_schema", return_value={})
@patch("app.stages.offer.load_task", return_value="prompt {idea} {research}")
@patch("app.stages.offer.load_system", return_value="sys")
@patch("app.stages.offer.call_claude", return_value=OFFER_OUTPUT_NO_OPTIONALS)
def test_offer_run_optional_fields_absent(mock_claude, *_):
    """subheadline and price_gbp default to None when absent from output."""
    idea = _idea()
    db = _mock_db()
    result = offer_stage.run(idea, _research(), db)
    added_obj = db.add.call_args[0][0]
    assert added_obj.subheadline is None
    assert added_obj.price_gbp is None


@patch("app.stages.offer.load_schema", return_value={})
@patch("app.stages.offer.load_task", return_value="prompt {idea} {research}")
@patch("app.stages.offer.load_system", return_value="sys")
@patch("app.stages.offer.call_claude", side_effect=RuntimeError("timeout"))
def test_offer_run_failure_marks_failed(mock_claude, *_):
    idea = _idea()
    db = _mock_db()
    with pytest.raises(RuntimeError, match="timeout"):
        offer_stage.run(idea, _research(), db)
    assert idea.status == "failed"


# ============================================================
# Asset stage — _explode()
# ============================================================

ASSET_OUTPUT = {
    "landing_page": {
        "headline": "h",
        "subheadline": "sub",
        "body": "body text",
        "cta_button_text": "click",
    },
    "outreach_messages": ["msg1", "msg2", "msg3"],
    "faq": [
        {"question": "q1", "answer": "a1"},
        {"question": "q2", "answer": "a2"},
    ],
    "survey": ["sq1", "sq2"],
}


def test_explode_total_asset_count():
    """1 landing page + 3 outreach + 2 faq + 2 survey = 8."""
    idea_id = uuid.uuid4()
    offer_id = uuid.uuid4()
    assets = _explode(ASSET_OUTPUT, idea_id, offer_id)
    assert len(assets) == 8


def test_explode_asset_types():
    idea_id = uuid.uuid4()
    offer_id = uuid.uuid4()
    assets = _explode(ASSET_OUTPUT, idea_id, offer_id)
    types = [a.asset_type for a in assets]
    assert types.count("landing_page") == 1
    assert types.count("outreach_message") == 3
    assert types.count("faq_item") == 2
    assert types.count("survey_question") == 2


def test_explode_content_formats():
    idea_id = uuid.uuid4()
    offer_id = uuid.uuid4()
    assets = _explode(ASSET_OUTPUT, idea_id, offer_id)

    by_type = {}
    for a in assets:
        by_type.setdefault(a.asset_type, []).append(a)

    # landing_page stored as sub-dict directly
    lp = by_type["landing_page"][0]
    assert lp.content["headline"] == "h"
    assert lp.content["cta_button_text"] == "click"

    # outreach wrapped in {"text": ...}
    for om in by_type["outreach_message"]:
        assert "text" in om.content
        assert om.content["text"] in ["msg1", "msg2", "msg3"]

    # faq stored as-is
    faq_questions = {a.content["question"] for a in by_type["faq_item"]}
    assert faq_questions == {"q1", "q2"}

    # survey wrapped in {"text": ...}
    for sq in by_type["survey_question"]:
        assert "text" in sq.content


def test_explode_ids_set_explicitly():
    """All asset IDs must be set before any DB flush."""
    idea_id = uuid.uuid4()
    offer_id = uuid.uuid4()
    assets = _explode(ASSET_OUTPUT, idea_id, offer_id)
    for a in assets:
        assert a.id is not None
        assert isinstance(a.id, uuid.UUID)


def test_explode_all_assets_reference_idea_and_offer():
    idea_id = uuid.uuid4()
    offer_id = uuid.uuid4()
    assets = _explode(ASSET_OUTPUT, idea_id, offer_id)
    for a in assets:
        assert a.idea_id == idea_id
        assert a.offer_id == offer_id


# ============================================================
# Asset stage — run()
# ============================================================

@patch("app.stages.asset.load_schema", return_value={})
@patch("app.stages.asset.load_task", return_value="prompt {idea} {research} {offer}")
@patch("app.stages.asset.load_system", return_value="sys")
@patch("app.stages.asset.call_claude", return_value=ASSET_OUTPUT)
def test_asset_run_happy_path(mock_claude, *_):
    idea = _idea()
    research = _research()
    offer = _offer()
    db = _mock_db()

    results = asset_stage.run(idea, research, offer, db)

    assert idea.status == "generating_assets"
    mock_claude.assert_called_once()

    # add_all called twice: once for assets, once for reviews
    assert db.add_all.call_count == 2
    assets_added, reviews_added = [c[0][0] for c in db.add_all.call_args_list]

    assert len(assets_added) == 8
    assert len(reviews_added) == 8

    # Every review references a valid asset id
    asset_ids = {a.id for a in assets_added}
    for review in reviews_added:
        assert review.asset_id in asset_ids

    assert len(results) == 8


@patch("app.stages.asset.load_schema", return_value={})
@patch("app.stages.asset.load_task", return_value="prompt {idea} {research} {offer}")
@patch("app.stages.asset.load_system", return_value="sys")
@patch("app.stages.asset.call_claude", side_effect=RuntimeError("model error"))
def test_asset_run_failure_marks_failed(mock_claude, *_):
    idea = _idea()
    db = _mock_db()
    with pytest.raises(RuntimeError, match="model error"):
        asset_stage.run(idea, _research(), _offer(), db)
    assert idea.status == "failed"


@patch("app.stages.asset.load_schema", return_value={})
@patch("app.stages.asset.load_task", return_value="prompt {idea} {research} {offer}")
@patch("app.stages.asset.load_system", return_value="sys")
@patch("app.stages.asset.call_claude", return_value=ASSET_OUTPUT)
def test_asset_run_max_tokens_is_large(mock_claude, *_):
    """Asset stage must request more tokens than default (verbose output)."""
    idea = _idea()
    db = _mock_db()
    asset_stage.run(idea, _research(), _offer(), db)
    _, kwargs = mock_claude.call_args
    assert kwargs.get("max_tokens", 0) >= 4096
