"""Idea Validator V1 — FastAPI application and all route handlers.

Route map:
    GET  /                              — serve the minimal UI (ui/index.html)
    GET  /health                        — liveness check
    GET  /ideas                         — list all ideas (newest first)
    POST /ideas                         — create a new idea
    GET  /ideas/{idea_id}               — fetch one idea
    POST /ideas/{idea_id}/validate      — run the full validation pipeline
    GET  /ideas/{idea_id}/research      — fetch research for an idea
    GET  /ideas/{idea_id}/offers        — fetch offers for an idea
    GET  /ideas/{idea_id}/assets        — fetch assets for an idea
    GET  /reviews/pending               — list all pending human reviews
    POST /reviews/{review_id}/approve   — approve a pending review
    POST /reviews/{review_id}/reject    — reject a pending review

All handlers are thin: validation and business logic live in workflow modules.
"""
import uuid
import logging
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

_UI_FILE = Path(__file__).parent.parent.parent / "ui" / "index.html"

from app.core.database import get_db
from app.models.orm import Asset, Idea, IdeaResearch, Offer
from app.schemas.api import (
    AssetRead,
    HumanReviewRead,
    IdeaCreate,
    IdeaRead,
    IdeaResearchRead,
    MessageResponse,
    OfferRead,
    ReviewDecision,
)
from app.workflow import review as review_workflow
from app.workflow.orchestrator import validate_idea

logger = logging.getLogger(__name__)

app = FastAPI(title="Idea Validator V1")


# ── UI ───────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def ui() -> str:
    """Serve the minimal single-page UI."""
    return _UI_FILE.read_text(encoding="utf-8")


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# ── Ideas ─────────────────────────────────────────────────────────────────────

@app.get("/ideas", response_model=list[IdeaRead])
def list_ideas(db: Session = Depends(get_db)) -> list[IdeaRead]:
    """List all ideas, newest first."""
    stmt = select(Idea).order_by(Idea.created_at.desc())
    ideas = list(db.execute(stmt).scalars().all())
    return [IdeaRead.model_validate(i) for i in ideas]


@app.post("/ideas", response_model=IdeaRead, status_code=201)
def create_idea(body: IdeaCreate, db: Session = Depends(get_db)) -> IdeaRead:
    """Create a new idea with status='new'."""
    idea = Idea(
        title=body.title,
        raw_description=body.raw_description,
        source=body.source,
    )
    db.add(idea)
    db.commit()
    db.refresh(idea)
    return IdeaRead.model_validate(idea)


@app.get("/ideas/{idea_id}", response_model=IdeaRead)
def get_idea(idea_id: uuid.UUID, db: Session = Depends(get_db)) -> IdeaRead:
    """Fetch a single idea by ID."""
    idea: Idea | None = db.get(Idea, idea_id)
    if idea is None:
        raise HTTPException(status_code=404, detail=f"Idea {idea_id} not found")
    return IdeaRead.model_validate(idea)


@app.post("/ideas/{idea_id}/validate", response_model=MessageResponse)
def trigger_validate(idea_id: uuid.UUID, db: Session = Depends(get_db)) -> MessageResponse:
    """Trigger the full validation pipeline for an idea.

    The idea must have status='new'. The pipeline runs synchronously and may
    take several seconds (multiple Claude calls). On success the idea status
    becomes 'ready_for_review'.
    """
    try:
        result = validate_idea(idea_id, db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return MessageResponse(
        message=f"Validation complete. {len(result.assets)} asset(s) ready for review."
    )


# ── Research ──────────────────────────────────────────────────────────────────

@app.get("/ideas/{idea_id}/research", response_model=IdeaResearchRead)
def get_research(idea_id: uuid.UUID, db: Session = Depends(get_db)) -> IdeaResearchRead:
    """Fetch the research record for an idea."""
    stmt = select(IdeaResearch).where(IdeaResearch.idea_id == idea_id)
    research: IdeaResearch | None = db.execute(stmt).scalars().first()
    if research is None:
        raise HTTPException(
            status_code=404,
            detail=f"No research found for idea {idea_id}",
        )
    return IdeaResearchRead.model_validate(research)


# ── Offers ────────────────────────────────────────────────────────────────────

@app.get("/ideas/{idea_id}/offers", response_model=list[OfferRead])
def get_offers(idea_id: uuid.UUID, db: Session = Depends(get_db)) -> list[OfferRead]:
    """Fetch all offers generated for an idea."""
    stmt = select(Offer).where(Offer.idea_id == idea_id).order_by(Offer.created_at)
    offers = list(db.execute(stmt).scalars().all())
    return [OfferRead.model_validate(o) for o in offers]


# ── Assets ────────────────────────────────────────────────────────────────────

@app.get("/ideas/{idea_id}/assets", response_model=list[AssetRead])
def get_assets(idea_id: uuid.UUID, db: Session = Depends(get_db)) -> list[AssetRead]:
    """Fetch all assets generated for an idea."""
    stmt = select(Asset).where(Asset.idea_id == idea_id).order_by(Asset.created_at)
    assets = list(db.execute(stmt).scalars().all())
    return [AssetRead.model_validate(a) for a in assets]


# ── Reviews ───────────────────────────────────────────────────────────────────

@app.get("/reviews/pending", response_model=list[HumanReviewRead])
def list_pending_reviews(db: Session = Depends(get_db)) -> list[HumanReviewRead]:
    """List all human reviews with status='pending', oldest first."""
    reviews = review_workflow.get_pending_reviews(db)
    return [HumanReviewRead.model_validate(r) for r in reviews]


@app.post("/reviews/{review_id}/approve", response_model=HumanReviewRead)
def approve_review(
    review_id: uuid.UUID,
    body: ReviewDecision,
    db: Session = Depends(get_db),
) -> HumanReviewRead:
    """Approve a pending review and mark the corresponding asset as approved."""
    try:
        review = review_workflow.approve_review(review_id, db, notes=body.reviewer_notes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return HumanReviewRead.model_validate(review)


@app.post("/reviews/{review_id}/reject", response_model=HumanReviewRead)
def reject_review(
    review_id: uuid.UUID,
    body: ReviewDecision,
    db: Session = Depends(get_db),
) -> HumanReviewRead:
    """Reject a pending review and mark the corresponding asset as rejected."""
    try:
        review = review_workflow.reject_review(review_id, db, notes=body.reviewer_notes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return HumanReviewRead.model_validate(review)
