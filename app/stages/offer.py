"""Offer stage for Idea Validator V1.

Responsibility: given an Idea and its IdeaResearch, call Claude to produce
one narrow, testable offer, validate the output, persist an Offer row, and
return it.

Status transitions (managed by this stage):
    researching → generating_offer   (set at start of run)
    any          → failed            (set on unrecoverable error)

The caller (orchestrator) is responsible for advancing status after success
(e.g. generating_offer → generating_assets).
"""
import logging

from sqlalchemy.orm import Session

from app.core.claude import call_claude
from app.core.prompts import load_system, load_task
from app.core.schemas import load_schema
from app.models.orm import Idea, IdeaResearch, Offer

logger = logging.getLogger(__name__)


def _format_research(research: IdeaResearch) -> str:
    """Render an IdeaResearch row as readable text for the offer prompt."""

    def bullet_list(items: list) -> str:
        return "\n".join(f"- {item}" for item in items)

    return "\n".join([
        f"Audience: {research.audience}",
        "",
        "Pain points:",
        bullet_list(research.pain_points),
        "",
        "Alternatives they currently use:",
        bullet_list(research.alternatives),
        "",
        "Buying triggers:",
        bullet_list(research.buying_triggers),
        "",
        "Risks:",
        bullet_list(research.risks),
        "",
        "Evidence summary:",
        research.evidence_summary,
    ])


def run(idea: Idea, research: IdeaResearch, db: Session) -> Offer:
    """Run the offer stage for the given idea and research.

    Args:
        idea:     The Idea ORM instance. Must already be persisted.
        research: The IdeaResearch row produced by the research stage.
        db:       An active SQLAlchemy Session. The caller owns the session lifecycle;
                  this function commits but does not close it.

    Returns:
        The newly persisted Offer row (status='draft').

    Raises:
        RuntimeError: Claude call failed after all retries.
        Any other exception from the DB layer is re-raised after marking the
        idea as failed.
    """
    logger.info("offer stage: starting  idea_id=%s", idea.id)

    try:
        # ── 1. Signal that offer generation is in progress ──────────────────
        idea.status = "generating_offer"
        db.commit()

        # ── 2. Build the user prompt ─────────────────────────────────────────
        idea_text = f"Title: {idea.title}\n\nDescription:\n{idea.raw_description}".strip()
        research_text = _format_research(research)
        user_prompt = load_task("generate_offer").format(
            idea=idea_text,
            research=research_text,
        )

        # ── 3. Call Claude ────────────────────────────────────────────────────
        data = call_claude(
            system_prompt=load_system("offer_agent"),
            user_prompt=user_prompt,
            schema=load_schema("offer_output"),
        )

        # ── 4. Map output to ORM row and persist ──────────────────────────────
        offer = Offer(
            idea_id=idea.id,
            research_id=research.id,
            audience_segment=data["audience_segment"],
            pain_point=data["pain_point"],
            offer_type=data["offer_type"],
            headline=data["headline"],
            subheadline=data.get("subheadline"),      # optional
            cta=data["cta"],
            price_gbp=data.get("price_gbp"),          # optional, may be null
            manual_delivery_plan=data["manual_delivery_plan"],
            raw_output=data,
        )
        db.add(offer)
        db.commit()
        db.refresh(offer)

        logger.info(
            "offer stage: complete  idea_id=%s  offer_id=%s",
            idea.id,
            offer.id,
        )
        return offer

    except Exception as exc:
        logger.error(
            "offer stage: failed  idea_id=%s  error=%s: %s",
            idea.id,
            type(exc).__name__,
            exc,
        )
        try:
            idea.status = "failed"
            db.commit()
        except Exception:
            db.rollback()
        raise
