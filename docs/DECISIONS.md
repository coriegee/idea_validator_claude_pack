# DECISIONS

## Decision: Project scope
### Chosen option
Internal single-operator MVP only

### Why
Reduces complexity and keeps focus on first working version

### Alternatives considered
- Multi-user SaaS architecture
- Fully autonomous validation platform

### Impact
All implementation should avoid auth, roles, and multi-tenant concerns

---

## Decision: Architecture style
### Chosen option
Single service with explicit orchestration

### Why
Easier to understand, debug, and maintain for V1

### Alternatives considered
- Multi-agent autonomous loop
- Microservices

### Impact
Keep workflow logic in a single orchestrator layer

---

## Decision: DB schema design
### Chosen option
Single migration file (sql/001_init.sql) with all tables created via `if not exists`

### Why
Simple for a single-operator V1. No migration runner needed locally — psql or Supabase SQL editor can apply it directly. `if not exists` makes it safe to re-run.

### Alternatives considered
- Alembic for managed migrations
- Separate migration files per table

### Impact
If schema changes are needed, add a sql/002_*.sql file. Do not edit 001 after it has been applied to a real database.

---

## Decision: Asset storage model
### Chosen option
One row per discrete asset in the `assets` table; `asset_type` column distinguishes type; `content` is JSONB

### Why
The asset_output schema produces multiple asset types (landing_page, outreach_messages[], faq[], survey[]). Storing each as a separate row allows independent review and approval per asset.

### Alternatives considered
- Single row per idea with a large JSONB blob
- Separate table per asset type

### Impact
The asset stage must explode model output into individual rows. The review workflow operates on individual asset rows.

---

## Decision: Synchronous SQLAlchemy sessions
### Chosen option
Synchronous engine + `sessionmaker` with psycopg binary driver

### Why
V1 is a single-operator tool with no concurrency requirements. Sync is simpler to reason about, easier to test, and avoids async context-manager boilerplate throughout all stages.

### Alternatives considered
- AsyncSession with asyncpg or psycopg async
- Tortoise ORM

### Impact
All DB operations are synchronous. FastAPI handles blocking I/O in a threadpool by default for sync endpoints. If concurrency becomes a need, migrate to AsyncSession in a later version.

---

## Decision: Lazy engine construction
### Chosen option
Engine created on first call to `get_engine()`, not at module import time

### Why
Importing `app.core.database` with `DATABASE_URL=""` would raise immediately and break the health test (and any future tests that don't need a DB).

### Alternatives considered
- Always-eager engine creation
- Using `pytest-mock` to patch the engine in tests

### Impact
`get_db()` and `get_engine()` raise `RuntimeError` at call time if `DATABASE_URL` is unset — clear enough for the operator to diagnose.

---

## Decision: Orchestrator validates only 'new' ideas
### Chosen option
`validate_idea()` raises `ValueError` if the idea status is anything other than `'new'`.

### Why
Prevents double-processing, re-running on partially-failed ideas, and running on already-completed ideas. For V1, manual status reset is the operator's recovery path if an idea needs reprocessing.

### Alternatives considered
- Allow re-running on 'failed' ideas
- Accept 'new' or 'failed' as valid starting states

### Impact
If a validation run fails mid-way (idea.status='failed'), the operator must reset `idea.status='new'` in the DB before re-triggering. This is acceptable for a single-operator V1 tool.

---

## Decision: ValidationResult is a dataclass
### Chosen option
`validate_idea()` returns a `@dataclass ValidationResult(idea, research, offer, assets)` rather than a plain tuple.

### Why
Named fields make API route code readable and prevent positional confusion. Dataclass is lightweight — no external dependencies, no Pydantic overhead for internal results.

### Impact
API routes access `result.idea`, `result.research`, etc. Tests can assert `isinstance(result, ValidationResult)`.

---

## Decision: Review decision syncs Asset.status atomically
### Chosen option
`approve_review` and `reject_review` update both `HumanReview.status` and `Asset.status` in the same transaction (single `db.commit()`).

### Why
The operator thinks of a decision as "approve/reject this asset". Having the asset status and review status diverge would be confusing. Syncing in one transaction avoids inconsistency even if the process crashes mid-way.

### Alternatives considered
- Derive asset status from review status at query time (no Asset.status column update)
- Let API routes update Asset.status separately

### Impact
`Asset.status` can be trusted directly (e.g. for filtering approved assets). The review workflow is the only place that should update `Asset.status` from 'pending'.

---

## Decision: Review workflow raises ValueError for guard conditions
### Chosen option
`approve_review` and `reject_review` raise `ValueError` if the review is not found or is not in 'pending' state.

### Why
These are programmer/operator errors, not transient failures. ValueError is the right exception type for invalid state. FastAPI route handlers will catch ValueError and return 400/404 as appropriate.

### Impact
Callers (routes) must handle ValueError. No silent no-ops.

---

## Decision: Asset ID generation — explicit Python UUID
### Chosen option
In `_explode()`, each `Asset` is constructed with an explicit `id=uuid.uuid4()` rather than relying on SQLAlchemy's column `default`.

### Why
SQLAlchemy applies `default=callable` at flush time, not at Python object construction time. Without an explicit ID, `asset.id` is `None` until after `db.flush()`, making it impossible to create `HumanReview(asset_id=asset.id)` in the same pass. Setting the ID explicitly in Python avoids a `db.flush()` call and keeps the persistence logic as a single `db.add_all + db.commit`.

### Alternatives considered
- `db.flush()` after adding Assets, then create Reviews — correct but adds a round-trip
- SQLAlchemy relationship (`Asset.reviews`) with cascade — more complex for V1

### Impact
All Asset rows have their UUID assigned in Python before hitting the DB. The `default=uuid.uuid4` on the ORM column serves as a fallback for any code paths that don't pass an explicit id.

---

## Decision: Asset content format
### Chosen option
- `landing_page`: stored as the sub-dict `{"headline", "subheadline", "body", "cta_button_text"}`
- `outreach_message`: stored as `{"text": <message string>}`
- `faq_item`: stored as `{"question": ..., "answer": ...}`
- `survey_question`: stored as `{"text": <question string>}`

### Why
Wrapping strings in a dict (`{"text": ...}`) keeps all `content` JSONB fields as objects, which is consistent and queryable. Avoids mixing string and object types in the same column.

### Alternatives considered
- Storing strings directly in content for outreach/survey items

### Impact
All asset content is a JSON object. Consumers always do `content["text"]` or `content["headline"]` — never treat content as a raw string.

---

## Decision: Stage function signature
### Chosen option
Each stage is a module with a single `run(idea, db)` function returning the persisted ORM row.

### Why
Simple and consistent. The orchestrator calls stages in sequence, passing the same `idea` and `db` objects through. Stages don't need to know about each other — they only need what they directly require (idea + optionally prior stage output).

### Alternatives considered
- Stage classes with `__call__`
- Stages as methods on an Orchestrator class

### Impact
- Research stage: `run(idea, db) -> IdeaResearch`
- Offer stage:    `run(idea, research, db) -> Offer`
- Asset stage:    `run(idea, research, offer, db) -> list[Asset]`
- Each stage commits its own result but does NOT advance idea.status to the next state; the orchestrator does that.

---

## Decision: Idea status on stage failure
### Chosen option
Each stage sets `idea.status = "failed"` and commits before re-raising exceptions.

### Why
Gives the operator clear visibility — a failed idea shows up as status="failed" rather than stuck in "researching" or "generating_offer". Recovery requires the operator to reset status manually.

### Alternatives considered
- Let the orchestrator handle failure status
- Use a separate error_message column

### Impact
The exception is always re-raised so callers know the stage failed. The "failed" status is a terminal state for V1.

---

## Decision: JSON Schema strictness
### Chosen option
Use `additionalProperties: false` on all top-level output schemas. Tighten nested object schemas (landing_page, faq items) to specify required fields rather than leaving them as bare `{"type": "object"}`.

### Why
Loose `{"type": "object"}` passes anything. Tightening to required subfields catches model output that is structurally correct at the top level but missing data needed for persistence. The asset stage maps each subfield to DB columns, so missing subfields would silently produce empty rows.

### Alternatives considered
- Leave nested objects loose and handle missing keys defensively in stage code
- Full JSON Schema with nested `$ref`s

### Impact
The `asset_output.json` schema now requires `headline/subheadline/body/cta_button_text` on `landing_page` and `question/answer` on each faq item. Model must return these or the call will retry.

---

## Decision: Anthropic client — sync, lazy, shared singleton
### Chosen option
Synchronous `anthropic.Anthropic` client, created once on first call, shared across the process

### Why
Consistent with the sync SQLAlchemy decision. A single shared client reuses the underlying HTTP connection pool and avoids re-reading the API key on every call.

### Alternatives considered
- `AsyncAnthropic` for async support
- Creating a new client per request

### Impact
Import `get_client()` from `app.core.claude`; never instantiate `anthropic.Anthropic` directly elsewhere.

---

## Decision: Retry strategy for Claude calls
### Chosen option
Up to 3 attempts. Exponential backoff (1 s, 2 s) for API-level errors (rate limit, server error, connection error). Immediate retry (no sleep) for JSON parse errors and schema validation errors.

### Why
API errors are transient infrastructure problems — backoff reduces hammering. Parse/schema errors are model output problems — retrying immediately gives the model another chance with no wasted time.

### Alternatives considered
- Fixed sleep for all error types
- No retries (fail fast)
- Feeding the error back to the model in a follow-up message

### Impact
Each `call_claude()` invocation may make up to 3 API calls. Callers should treat the returned dict as validated and not re-validate unless they have additional constraints.

---

## Decision: Prompt strategy
### Chosen option
Prompt files stored in repo as .md files; loaded fresh on each call by app/core/prompts.py

### Why
Makes prompts inspectable, editable, and versionable. No cache means edits take effect without restart during development.

### Alternatives considered
- Inline prompts in code
- Remote prompt management
- Jinja2 templates

### Impact
Task prompts are Python format strings (use `str.format(**kwargs)`). System prompts are used as-is. Callers do substitution — the loader is a pure file reader.

### Template variable conventions
| Prompt file        | Variables required          |
|--------------------|------------------------------|
| validate_idea.md   | `{idea}`                    |
| generate_offer.md  | `{idea}`, `{research}`      |
| build_assets.md    | `{idea}`, `{research}`, `{offer}` |
| score_results.md   | `{results}`                 |

---

## Decision: Test strategy — unit tests mock everything, integration tests are opt-in
### Chosen option
Unit tests (the default `pytest` run) mock all external dependencies (DB session, `call_claude`, file loaders). Integration tests live in `tests/test_integration.py`, are marked `@pytest.mark.integration`, and are skipped automatically unless `DATABASE_URL` and `ANTHROPIC_API_KEY` are set.

### Why
The unit suite must run fast with no infrastructure. Integration tests are only meaningful once a real DB is provisioned; gating them on env vars makes CI safe by default while making it easy to run them locally when ready.

### Alternatives considered
- pytest fixtures with `pytest-postgresql` for an in-process DB
- Separate `tests/integration/` directory with a conftest skip

### Impact
`pytest` (no args) always passes in any environment. `DATABASE_URL=<url> ANTHROPIC_API_KEY=<key> pytest` runs everything including the full pipeline smoke test.
