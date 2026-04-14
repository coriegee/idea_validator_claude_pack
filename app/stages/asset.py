"""Asset stage for Idea Validator V1.

Responsibility: given an Idea, IdeaResearch, and Offer, call Claude to
produce a composite validation asset bundle, validate the output, explode
it into individual Asset rows, create a pending HumanReview record for each
Asset, persist everything, and return the list of Assets.

Status transitions (managed by this stage):
    generating_offer → generating_assets   (set at start of run)
    any               → failed             (set on unrecoverable error)

The caller (orchestrator) is responsible for advancing status after success
(generating_assets → ready_for_review).

Explosion map (one call_claude result → multiple DB rows):
    data["landing_page"]         →  1 Asset (type='landing_page')
    data["outreach_messages"][i] →  1 Asset per message (type='outreach_message')
    data["faq"][i]               →  1 Asset per item    (type='faq_item')
    data["survey"][i]            →  1 Asset per question(type='survey_question')
    Each Asset also gets one HumanReview row (status='pending').

Note on IDs: Asset.id is set explicitly via uuid.uuid4() in _explode() so
that HumanReview rows can reference asset.id before the session is flushed.
"""
import logging
import uuid

from sqlalchemy.orm import Session

from app.core.claude import call_claude
from app.core.prompts import load_system, load_task
from app.core.schemas import load_schema
from app.models.orm import Asset, HumanReview, Idea, IdeaResearch, Offer

logger = logging.getLogger(__name__)


# ── Prompt formatters ─────────────────────────────────────────────────────────

def _format_research(research: IdeaResearch) -> str:
    """Render IdeaResearch as readable text for the asset prompt."""
    def bullets(items: list) -> str:
        return "\n".join(f"- {x}" for x in items)

    return "\n".join([
        f"Audience: {research.audience}",
        "",
        "Pain points:",
        bullets(research.pain_points),
        "",
        "Alternatives they currently use:",
        bullets(research.alternatives),
        "",
        "Buying triggers:",
        bullets(research.buying_triggers),
        "",
        "Risks:",
        bullets(research.risks),
        "",
        "Evidence summary:",
        research.evidence_summary,
    ])


def _format_offer(offer: Offer) -> str:
    """Render an Offer row as readable text for the asset prompt."""
    lines = [
        f"Audience segment: {offer.audience_segment}",
        f"Pain point: {offer.pain_point}",
        f"Offer type: {offer.offer_type}",
        f"Headline: {offer.headline}",
    ]
    if offer.subheadline:
        lines.append(f"Subheadline: {offer.subheadline}")
    lines.append(f"CTA: {offer.cta}")
    if offer.price_gbp is not None:
        lines.append(f"Price (GBP): {offer.price_gbp}")
    lines += ["", "Manual delivery plan:", offer.manual_delivery_plan]
    return "\n".join(lines)


# ── Explosion logic ───────────────────────────────────────────────────────────

def _explode(
    data: dict,
    idea_id: uuid.UUID,
    offer_id: uuid.UUID,
) -> list[Asset]:
    """Convert a validated asset_output dict into individual Asset ORM objects.

    Each Asset gets an explicit UUID set in Python (not deferred to DB default)
    so that HumanReview rows can reference asset.id immediately.

    Content storage format:
        landing_page     — the sub-dict as-is
        outreach_message — {"text": <message string>}
        faq_item         — {"question": ..., "answer": ...}
        survey_question  — {"text": <question string>}
    """
    assets: list[Asset] = []

    # ── Landing page (always exactly 1) ─────────────────────────────────────
    assets.append(Asset(
        id=uuid.uuid4(),
        idea_id=idea_id,
        offer_id=offer_id,
        asset_type="landing_page",
        content=data["landing_page"],
        raw_output=data,
    ))

    # ── Outreach messages (1 row per message) ────────────────────────────────
    for msg in data["outreach_messages"]:
        assets.append(Asset(
            id=uuid.uuid4(),
            idea_id=idea_id,
            offer_id=offer_id,
            asset_type="outreach_message",
            content={"text": msg},
            raw_output=data,
        ))

    # ── FAQ items (1 row per item) ───────────────────────────────────────────
    for item in data["faq"]:
        assets.append(Asset(
            id=uuid.uuid4(),
            idea_id=idea_id,
            offer_id=offer_id,
            asset_type="faq_item",
            content=item,   # already {"question": ..., "answer": ...}
            raw_output=data,
        ))

    # ── Survey questions (1 row per question) ────────────────────────────────
    for q in data["survey"]:
        assets.append(Asset(
            id=uuid.uuid4(),
            idea_id=idea_id,
            offer_id=offer_id,
            asset_type="survey_question",
            content={"text": q},
            raw_output=data,
        ))

    return assets


# ── Stage entry point ─────────────────────────────────────────────────────────

def run(
    idea: Idea,
    research: IdeaResearch,
    offer: Offer,
    db: Session,
) -> list[Asset]:
    """Run the asset stage.

    Args:
        idea:     Persisted Idea row.
        research: Persisted IdeaResearch row from the research stage.
        offer:    Persisted Offer row from the offer stage.
        db:       Active SQLAlchemy Session. Caller owns lifecycle; this
                  function commits but does not close.

    Returns:
        List of persisted Asset rows (each with a corresponding pending
        HumanReview row in the DB).

    Raises:
        RuntimeError: Claude call failed after all retries.
        Any other exception is re-raised after marking idea as failed.
    """
    logger.info("asset stage: starting  idea_id=%s", idea.id)

    try:
        # ── 1. Signal progress ────────────────────────────────────────────────
        idea.status = "generating_assets"
        db.commit()

        # ── 2. Build the user prompt ──────────────────────────────────────────
        idea_text     = f"Title: {idea.title}\n\nDescription:\n{idea.raw_description}".strip()
        research_text = _format_research(research)
        offer_text    = _format_offer(offer)
        user_prompt   = load_task("build_assets").format(
            idea=idea_text,
            research=research_text,
            offer=offer_text,
        )

        # ── 3. Call Claude (larger max_tokens — asset output is verbose) ──────
        data = call_claude(
            system_prompt=load_system("asset_agent"),
            user_prompt=user_prompt,
            schema=load_schema("asset_output"),
            max_tokens=8192,
        )

        # ── 4. Explode → Asset rows + HumanReview rows ────────────────────────
        assets  = _explode(data, idea.id, offer.id)
        reviews = [HumanReview(asset_id=asset.id) for asset in assets]

        db.add_all(assets)
        db.add_all(reviews)
        db.commit()

        for asset in assets:
            db.refresh(asset)

        logger.info(
            "asset stage: complete  idea_id=%s  assets=%d  reviews=%d",
            idea.id,
            len(assets),
            len(reviews),
        )
        return assets

    except Exception as exc:
        logger.error(
            "asset stage: failed  idea_id=%s  error=%s: %s",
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
