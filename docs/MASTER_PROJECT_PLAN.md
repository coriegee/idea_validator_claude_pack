# MASTER_PROJECT_PLAN

## Project
Idea Validator V1

## Goal
Build a small internal tool that takes a business idea and prepares a fast validation package for human review.

## V1 must do
1. create and store an idea
2. run research on the idea with Claude
3. generate one narrow offer with Claude
4. generate validation assets with Claude
5. validate outputs against schemas
6. save everything to Postgres
7. create human review records for public-facing assets
8. expose the workflow through FastAPI
9. optionally provide a minimal internal UI

## Out of scope
- autonomous posting
- outbound sending
- ad integrations
- browser automation
- vector DB / long-term memory
- multi-user auth
- billing
- experiment launch automation
- managed-agent framework complexity

## Stack
- Python
- FastAPI
- Postgres via Supabase
- SQLAlchemy 2.x preferred
- Pydantic
- Anthropic Messages API
- prompt files in repo
- JSON schemas in repo
- plain SQL migrations

## Principles
- keep it simple
- explicit orchestration, no open-ended agent loops
- schema-validate all model outputs
- human review before public-facing use
- no fake social proof or vanity-metric “success”
- single internal operator for V1

## Core entities
- ideas
- idea_research
- offers
- experiments
- assets
- human_reviews
- judgments
- metrics

## Main workflow
POST /ideas
POST /ideas/{id}/validate
System runs:
- research
- offer generation
- asset generation
- persistence
- review record creation

## Required routes
- POST /ideas
- GET /ideas/{id}
- POST /ideas/{id}/validate
- GET /ideas/{id}/research
- GET /ideas/{id}/offers
- GET /ideas/{id}/assets
- GET /reviews/pending
- POST /reviews/{id}/approve
- POST /reviews/{id}/reject

## Canonical statuses

### Idea
- new
- researching
- generating_offer
- generating_assets
- ready_for_review
- reviewed
- archived
- failed

### Offer
- draft
- approved
- retired

### Asset / review
- pending
- approved
- rejected

## Definition of done
A single operator can:
- start the app
- create an idea
- trigger validation
- inspect research, offer, and assets
- see pending review items
- approve/reject review items
- confirm all outputs are persisted
