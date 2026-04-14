"""Pydantic request/response schemas for all V1 API endpoints.

Naming convention:
  <Entity>Create  — request body for POST (create) endpoints
  <Entity>Read    — response body for GET endpoints

All Read schemas use model_config = ConfigDict(from_attributes=True) so they
can be constructed directly from SQLAlchemy ORM instances via model_validate().
"""
import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


# ============================================================
# IDEAS
# ============================================================
class IdeaCreate(BaseModel):
    title: str
    raw_description: str = ""
    source: str = "manual"


class IdeaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    raw_description: str
    source: str
    status: str
    created_at: datetime
    updated_at: datetime


# ============================================================
# IDEA RESEARCH
# ============================================================
class IdeaResearchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    idea_id: uuid.UUID
    audience: str
    pain_points: list[Any]
    alternatives: list[Any]
    buying_triggers: list[Any]
    risks: list[Any]
    evidence_summary: str
    created_at: datetime


# ============================================================
# OFFERS
# ============================================================
class OfferRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    idea_id: uuid.UUID
    research_id: Optional[uuid.UUID]
    audience_segment: str
    pain_point: str
    offer_type: str
    headline: str
    subheadline: Optional[str]
    cta: str
    price_gbp: Optional[int]
    manual_delivery_plan: str
    status: str
    created_at: datetime
    updated_at: datetime


# ============================================================
# ASSETS
# ============================================================
class AssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    idea_id: uuid.UUID
    offer_id: Optional[uuid.UUID]
    asset_type: str
    content: Any
    status: str
    created_at: datetime
    updated_at: datetime


# ============================================================
# HUMAN REVIEWS
# ============================================================
class HumanReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    asset_id: uuid.UUID
    reviewer_notes: Optional[str]
    status: str
    decided_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class ReviewDecision(BaseModel):
    """Request body for approve/reject review endpoints."""
    reviewer_notes: Optional[str] = None


# ============================================================
# JUDGMENTS
# ============================================================
class JudgmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    idea_id: uuid.UUID
    verdict: str
    confidence: Optional[float]
    rationale: str
    evidence: list[Any]
    created_at: datetime


# ============================================================
# GENERIC RESPONSES
# ============================================================
class MessageResponse(BaseModel):
    """Generic single-field response for acknowledge-only endpoints."""
    message: str
