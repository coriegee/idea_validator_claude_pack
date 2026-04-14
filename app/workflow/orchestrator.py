"""Orchestrator for Idea Validator V1.

The single public entry point is ``validate_idea()``, which runs the full
pipeline in sequence:

    research stage  → sets idea.status = 'researching'
    offer stage     → sets idea.status = 'generating_offer'
    asset stage     → sets idea.status = 'generating_assets'
    orchestrator    → sets idea.status = 'ready_for_review'

Each stage handles its own status transitions and marks the idea as 'failed'
on error before re-raising. The orchestrator's only responsibilities are:
  - Validating preconditions (idea exists, status is 'new')
  - Calling the three stages in order
  - Setting the final 'ready_for_review' status on success
  - Returning a structured result
"""
import logging
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.orm import Asset, Idea, IdeaResearch, Offer
from app.stages import asset as asset_stage
from app.stages import offer as offer_stage
from app.stages import research as research_stage

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """All persisted rows produced by a successful validation run."""
    idea: Idea
    research: IdeaResearch
    offer: Offer
    assets: list[Asset]


def validate_idea(idea_id: uuid.UUID, db: Session) -> ValidationResult:
    """Run the full validation pipeline for an idea.

    Args:
        idea_id: UUID of the Idea row to validate.
        db:      Active SQLAlchemy Session. Caller owns the session lifecycle.

    Returns:
        ValidationResult containing all persisted rows.

    Raises:
        ValueError: idea not found, or idea.status is not 'new'.
        RuntimeError: a stage failed after exhausting retries (idea.status
                      will already be set to 'failed' by the stage).
    """
    logger.info("orchestrator: starting  idea_id=%s", idea_id)

    # ── 1. Fetch and check preconditions ─────────────────────────────────────
    idea: Idea | None = db.get(Idea, idea_id)
    if idea is None:
        raise ValueError(f"Idea {idea_id} not found")
    if idea.status != "new":
        raise ValueError(
            f"Idea {idea_id} cannot be validated: "
            f"status is {idea.status!r} (expected 'new')"
        )

    # ── 2. Research stage ─────────────────────────────────────────────────────
    # Sets idea.status = 'researching', persists IdeaResearch, returns it.
    research = research_stage.run(idea, db)

    # ── 3. Offer stage ────────────────────────────────────────────────────────
    # Sets idea.status = 'generating_offer', persists Offer, returns it.
    offer = offer_stage.run(idea, research, db)

    # ── 4. Asset stage ────────────────────────────────────────────────────────
    # Sets idea.status = 'generating_assets', persists Assets + HumanReviews.
    assets = asset_stage.run(idea, research, offer, db)

    # ── 5. Mark pipeline complete ─────────────────────────────────────────────
    idea.status = "ready_for_review"
    db.commit()

    logger.info(
        "orchestrator: complete  idea_id=%s  assets=%d  pending_reviews=%d",
        idea_id,
        len(assets),
        len(assets),  # one review per asset
    )
    return ValidationResult(idea=idea, research=research, offer=offer, assets=assets)
