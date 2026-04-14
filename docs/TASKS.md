# TASKS

## Rules
- Move tasks across statuses explicitly
- Do not start optional UI work until core backend flow is working
- Keep notes brief and concrete

## Status legend
- TODO
- IN_PROGRESS
- BLOCKED
- DONE

| ID | Task | Status | Notes |
|---|---|---|---|
| 1 | Finalize V1 product spec | DONE | Bootstrap spec created; may refine during implementation |
| 2 | Define repo scaffold | DONE | Basic structure in place |
| 3 | Build full DB schema + migrations | DONE | Full schema in sql/001_init.sql — all 8 entities, FK constraints, check constraints, indexes, updated_at triggers |
| 4 | Implement ORM + Pydantic models | DONE | app/models/orm.py (8 mapped classes), app/schemas/api.py (Create/Read schemas), app/core/database.py (lazy engine + get_db) |
| 5 | Build Anthropic client wrapper | DONE | app/core/claude.py — lazy client, call_claude(), code-fence stripping, retries with backoff |
| 6 | Implement prompt loader | DONE | app/core/prompts.py (load_prompt/load_system/load_task); expanded all 4 task prompts to {variable} templates |
| 7 | Create JSON schemas | DONE | app/core/schemas.py (load_schema); tightened asset_output.json (landing_page + faq sub-schemas); all 4 schemas load and validate correctly |
| 8 | Implement research stage | DONE | app/stages/research.py — sets status=researching, calls Claude, persists IdeaResearch, marks failed on error |
| 9 | Implement offer stage | DONE | app/stages/offer.py — sets status=generating_offer, formats research as text, calls Claude, persists Offer (handles optional subheadline/price_gbp) |
| 10 | Implement asset stage | DONE | app/stages/asset.py — explodes model output into Asset rows (landing_page/outreach_message/faq_item/survey_question) + HumanReview per asset; explicit UUIDs avoid flush dependency |
| 11 | Implement review workflow | DONE | app/workflow/review.py — get_pending_reviews, approve_review, reject_review; syncs Asset.status on each decision |
| 12 | Implement orchestrator | DONE | app/workflow/orchestrator.py — validate_idea(idea_id, db) chains 3 stages, sets ready_for_review, returns ValidationResult dataclass |
| 13 | Implement API routes | DONE | 9 routes in app/api/main.py; 14 unit tests all pass |
| 14 | Add local setup docs | DONE | README.md rewritten with full install/configure/migrate/run/test/layout sections; .env.example model updated to claude-sonnet-4-6; pyproject.toml gets [tool.pytest.ini_options] |
| 15 | Add tests | DONE | 49 unit tests pass (no DB/key needed); 4 integration tests skip cleanly until DB+key set; markers registered in pyproject.toml |
| 16 | Add minimal UI | DONE | ui/index.html (vanilla JS, no deps); GET / serves it; GET /ideas list endpoint added; 3 new tests |
| 17 | Final verification runbook | DONE | docs/RUNBOOK.md — 8-section checklist covering pre-flight, migration, unit tests, server start, full curl walkthrough, integration tests, troubleshooting |
