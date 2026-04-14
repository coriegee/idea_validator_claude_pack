"""Review workflow for Idea Validator V1.

Provides the three operations the operator uses to action generated assets:
    get_pending_reviews(db)                       -> list[HumanReview]
    approve_review(review_id, db, notes=None)     -> HumanReview
    reject_review(review_id, notes=None, db)      -> HumanReview

When a review is decided (approved or rejected):
  - HumanReview.status is set to 'approved' or 'rejected'
  - HumanReview.reviewer_notes is set (may be None)
  - HumanReview.decided_at is set to now (UTC)
  - The corresponding Asset.status is synced to match

All functions commit within themselves and return the refreshed HumanReview.
Callers do not need to commit separately.
"""
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.orm import Asset, HumanReview

logger = logging.getLogger(__name__)


def get_pending_reviews(db: Session) -> list[HumanReview]:
    """Return all HumanReview records with status='pending', oldest first.

    Args:
        db: Active SQLAlchemy Session.

    Returns:
        List of pending HumanReview rows (may be empty).
    """
    stmt = (
        select(HumanReview)
        .where(HumanReview.status == "pending")
        .order_by(HumanReview.created_at)
    )
    return list(db.execute(stmt).scalars().all())


def _decide(
    review_id: uuid.UUID,
    decision: str,
    notes: str | None,
    db: Session,
) -> HumanReview:
    """Shared logic for approve and reject.

    Updates both the HumanReview row and the associated Asset row, then commits.

    Raises:
        ValueError: review_id not found, or review is not in 'pending' state.
    """
    review: HumanReview | None = db.get(HumanReview, review_id)
    if review is None:
        raise ValueError(f"HumanReview {review_id} not found")
    if review.status != "pending":
        raise ValueError(
            f"HumanReview {review_id} cannot be decided: "
            f"current status is {review.status!r} (expected 'pending')"
        )

    review.status = decision
    review.reviewer_notes = notes
    review.decided_at = datetime.now(timezone.utc)

    # Keep the Asset status in sync with the review decision
    asset: Asset | None = db.get(Asset, review.asset_id)
    if asset is not None:
        asset.status = decision  # 'approved' or 'rejected'
    else:
        logger.warning(
            "review %s: asset %s not found — review updated but asset status unchanged",
            review_id,
            review.asset_id,
        )

    db.commit()
    db.refresh(review)

    logger.info(
        "review %s: %s  asset_id=%s  notes=%r",
        review_id,
        decision,
        review.asset_id,
        notes,
    )
    return review


def approve_review(
    review_id: uuid.UUID,
    db: Session,
    notes: str | None = None,
) -> HumanReview:
    """Approve a pending review and mark the corresponding asset as approved.

    Args:
        review_id: UUID of the HumanReview to approve.
        db:        Active SQLAlchemy Session.
        notes:     Optional reviewer notes.

    Returns:
        The updated HumanReview row.

    Raises:
        ValueError: review not found or already decided.
    """
    return _decide(review_id, "approved", notes, db)


def reject_review(
    review_id: uuid.UUID,
    db: Session,
    notes: str | None = None,
) -> HumanReview:
    """Reject a pending review and mark the corresponding asset as rejected.

    Args:
        review_id: UUID of the HumanReview to reject.
        db:        Active SQLAlchemy Session.
        notes:     Optional reviewer notes explaining the rejection.

    Returns:
        The updated HumanReview row.

    Raises:
        ValueError: review not found or already decided.
    """
    return _decide(review_id, "rejected", notes, db)
