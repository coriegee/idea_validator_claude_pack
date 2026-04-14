# STATE

## Current status
ALL TASKS DONE. Backend + UI complete. Every task 1–17 is done.

## Implemented
- Repository scaffold
- Minimal FastAPI app with health endpoint
- Full SQL migration (sql/001_init.sql) — 8 tables, constraints, indexes, triggers
- app/core/database.py — lazy engine, session factory, get_db dependency
- app/core/claude.py — lazy Anthropic client, call_claude() with retry + fence stripping
- app/core/prompts.py — load_system/load_task; reads .md files from prompts/
- app/core/schemas.py — load_schema(); reads .json files from schemas/
- app/models/orm.py — SQLAlchemy 2.x mapped classes for all 8 entities
- app/schemas/api.py — Pydantic Create/Read schemas for all API-facing entities
- app/stages/research.py — run(idea, db) -> IdeaResearch
- app/stages/offer.py    — run(idea, research, db) -> Offer
- app/stages/asset.py    — run(idea, research, offer, db) -> list[Asset]
- app/workflow/review.py — get_pending_reviews / approve_review / reject_review
- app/workflow/orchestrator.py — validate_idea(idea_id, db) -> ValidationResult
  - Checks idea exists and status='new' (raises ValueError otherwise)
  - Chains: research -> offer -> asset stages
  - Sets idea.status='ready_for_review' on success
  - Stage exceptions propagate up (stages already set status='failed')
- app/api/main.py — all 9 API routes (+ /health):
  POST   /ideas                    — create idea (201)
  GET    /ideas/{id}               — get idea (404 if missing)
  POST   /ideas/{id}/validate      — trigger orchestrator (400 on ValueError)
  GET    /ideas/{id}/research      — get research (404 if missing)
  GET    /ideas/{id}/offers        — get offers list
  GET    /ideas/{id}/assets        — get assets list
  GET    /reviews/pending          — list pending reviews
  POST   /reviews/{id}/approve     — approve review (400 on ValueError)
  POST   /reviews/{id}/reject      — reject review (400 on ValueError)
- prompts/system/ — 5 system prompts
- prompts/tasks/ — 4 task templates with {variable} placeholders
- schemas/ — 4 validated JSON output schemas
- tests/test_health.py — basic health test
- tests/test_routes.py — 14 route unit tests (all pass, mock DB)
- README.md — full setup guide: prerequisites, install, configure, migrate, run, API examples, test, project layout
- .env.example — canonical env template (model updated to claude-sonnet-4-6)
- pyproject.toml — [tool.pytest.ini_options] with testpaths + integration marker
- tests/test_stages.py — 14 unit tests for research/offer/asset stages (call_claude mocked)
- tests/test_workflow.py — 20 unit tests for review workflow + orchestrator (DB mocked)
- tests/test_integration.py — 4 integration smoke tests (skipped unless DATABASE_URL+ANTHROPIC_API_KEY set)
- ui/index.html — single-page vanilla JS UI (no external deps):
  - Sidebar: create-idea form + ideas list with status badges
  - Main panel: idea detail with research/offer/assets in collapsible cards
  - Assets: per-asset approve/reject with optional notes
  - Validate button with live spinner during pipeline run
  - Served at GET / via HTMLResponse (no aiofiles dependency needed)
- GET /ideas added — list all ideas newest-first (required by UI)
- Total unit tests: 52 passing, 4 skipped (integration)
- docs/RUNBOOK.md — 8-section end-to-end verification checklist:
  1. Pre-flight (Python, venv, .env, DB connectivity)
  2. Apply migration (sql/001_init.sql)
  3. Unit tests (pytest, no infrastructure needed)
  4. Start server + health check
  5. Manual curl walkthrough (create → validate → inspect → review)
  6. Integration tests (pytest -m integration)
  7. Troubleshooting (stuck ideas, schema errors, missing env vars)
  8. Verification complete checklist

## Missing
Nothing. All V1 tasks complete.

## Current next step
Operate the tool. Open http://localhost:8000 after starting uvicorn.

## Last updated
2026-04-13
