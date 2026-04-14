"""Research stage for Idea Validator V1.

Responsibility: given an Idea, call Claude to produce structured market
research, validate the output against the JSON schema, persist an
IdeaResearch row, and return it.

Status transitions (managed by this stage):
    new → researching          (set at start of run)
    any  → failed              (set on unrecoverable error)

The caller (orchestrator) is responsible for advancing status after success
(e.g. researching → generating_offer).
"""
import logging

from sqlalchemy.orm import Session

from app.core.claude import call_claude
from app.core.prompts import load_system, load_task
from app.core.schemas import load_schema
from app.models.orm import Idea, IdeaResearch

logger = logging.getLogger(__name__)


def run(idea: Idea, db: Session) -> IdeaResearch:
    """Run the research stage for the given idea.

    Args:
        idea: The Idea ORM instance to research. Must already be persisted.
        db:   An active SQLAlchemy Session. The caller owns the session lifecycle;
              this function commits but does not close it.

    Returns:
        The newly persisted IdeaResearch row.

    Raises:
        RuntimeError: Claude call failed after all retries.
        Any other exception from the DB layer is re-raised after marking the
        idea as failed.
    """
    logger.info("research stage: starting  idea_id=%s title=%r", idea.id, idea.title)

    try:
        # ── 1. Signal that research is in progress ──────────────────────────
        idea.status = "researching"
        db.commit()

        # ── 2. Build the user prompt ────────────────────────────────────────
        idea_text = f"Title: {idea.title}\n\nDescription:\n{idea.raw_description}".strip()
        user_prompt = load_task("validate_idea").format(idea=idea_text)

        # ── 3. Call Claude (retries handled inside call_claude) ─────────────
        data = call_claude(
            system_prompt=load_system("research_agent"),
            user_prompt=user_prompt,
            schema=load_schema("research_output"),
        )

        # ── 4. Map output to ORM row and persist ────────────────────────────
        research = IdeaResearch(
            idea_id=idea.id,
            audience=data["audience"],
            pain_points=data["pain_points"],
            alternatives=data["alternatives"],
            buying_triggers=data["buying_triggers"],
            risks=data["risks"],
            evidence_summary=data["evidence_summary"],
            raw_output=data,
        )
        db.add(research)
        db.commit()
        db.refresh(research)

        logger.info(
            "research stage: complete  idea_id=%s  research_id=%s",
            idea.id,
            research.id,
        )
        return research

    except Exception as exc:
        logger.error(
            "research stage: failed  idea_id=%s  error=%s: %s",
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
