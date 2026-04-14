# Idea Validator V1

Internal single-operator tool that takes a raw business idea and produces a structured
validation package: market research, a narrow offer, and public-facing assets (landing
page, outreach messages, FAQ, survey questions) — all queued for human review.

---

## Prerequisites

- Python 3.11+
- PostgreSQL 14+ **or** a [Supabase](https://supabase.com) project
- Anthropic API key

---

## Install

```bash
# 1. Clone and enter the repo
git clone <repo-url>
cd idea_validator_claude_pack

# 2. Create a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install runtime dependencies
pip install -e .

# 4. Install dev/test dependencies
pip install -e ".[dev]"
```

---

## Configure

```bash
cp .env.example .env
```

Edit `.env` and fill in the real values:

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string. Format: `postgresql+psycopg://user:pass@host:port/dbname` |
| `ANTHROPIC_API_KEY` | Your Anthropic API key from console.anthropic.com |
| `ANTHROPIC_MODEL` | Claude model ID (default: `claude-sonnet-4-6`) |
| `APP_ENV` | `development` or `production` |
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, or `ERROR` |

### Supabase connection string

In your Supabase project go to **Settings → Database → Connection string → URI**
and copy the `postgresql://...` URL. Replace `postgresql://` with
`postgresql+psycopg://` so the psycopg3 driver is used.

---

## Apply the database migration

The entire schema is in a single file. Run it once against your database:

```bash
# Local PostgreSQL
psql -d idea_validator -f sql/001_init.sql

# Supabase — paste the contents of sql/001_init.sql into the SQL editor
# (Dashboard → SQL Editor → New query → paste → Run)
```

The migration uses `CREATE TABLE IF NOT EXISTS` and `CREATE OR REPLACE` throughout,
so it is safe to re-run.

If the schema changes in future, add `sql/002_*.sql` — do **not** edit `001_init.sql`
after it has been applied to a live database.

---

## Run the API

```bash
uvicorn app.api.main:app --reload
```

The server starts on `http://localhost:8000`.

Interactive docs: `http://localhost:8000/docs`

---

## API quick reference

### Create an idea

```bash
curl -s -X POST http://localhost:8000/ideas \
  -H "Content-Type: application/json" \
  -d '{"title": "AI writing coach", "raw_description": "A tool that gives real-time feedback on clarity and tone while you write."}' \
  | python -m json.tool
```

### Trigger validation

```bash
curl -s -X POST http://localhost:8000/ideas/<idea-id>/validate | python -m json.tool
```

This runs the full pipeline synchronously (research → offer → assets). It may take
20–60 seconds depending on model response times.

### Check results

```bash
# Idea status (should be 'ready_for_review' after validate)
curl -s http://localhost:8000/ideas/<idea-id> | python -m json.tool

# Research
curl -s http://localhost:8000/ideas/<idea-id>/research | python -m json.tool

# Offer
curl -s http://localhost:8000/ideas/<idea-id>/offers | python -m json.tool

# Assets
curl -s http://localhost:8000/ideas/<idea-id>/assets | python -m json.tool
```

### Review assets

```bash
# List pending reviews
curl -s http://localhost:8000/reviews/pending | python -m json.tool

# Approve
curl -s -X POST http://localhost:8000/reviews/<review-id>/approve \
  -H "Content-Type: application/json" \
  -d '{"reviewer_notes": "Looks good"}' | python -m json.tool

# Reject
curl -s -X POST http://localhost:8000/reviews/<review-id>/reject \
  -H "Content-Type: application/json" \
  -d '{"reviewer_notes": "Too generic"}' | python -m json.tool
```

---

## Run tests

```bash
pytest
```

Tests use mocked DB sessions and do not require a running database or API key.

---

## Project layout

```
app/
  api/main.py          FastAPI app + all route handlers
  core/
    claude.py          Anthropic client wrapper (lazy init, retries, fence stripping)
    config.py          Settings loaded from environment / .env
    database.py        SQLAlchemy engine + get_db FastAPI dependency
    prompts.py         Prompt file loader
    schemas.py         JSON schema loader
  models/orm.py        SQLAlchemy 2.x ORM mapped classes (8 entities)
  schemas/api.py       Pydantic request/response schemas
  stages/
    research.py        Research stage: calls Claude, persists IdeaResearch
    offer.py           Offer stage: calls Claude, persists Offer
    asset.py           Asset stage: calls Claude, explodes output into Asset rows
  workflow/
    orchestrator.py    validate_idea() — chains all three stages
    review.py          approve_review() / reject_review() / get_pending_reviews()
docs/
  DECISIONS.md         Architectural decisions log
  MASTER_PROJECT_PLAN.md
  STATE.md             Current implementation status
  TASKS.md             Task tracker
  V1_SPEC.md           Product specification
prompts/
  system/              System prompt files (.md)
  tasks/               Task prompt templates (.md) with {variable} placeholders
schemas/               JSON Schema files for validating Claude output
sql/
  001_init.sql         Full DB schema migration (all 8 tables)
tests/
  test_health.py       Health endpoint test
  test_routes.py       Route unit tests (14 tests, mock DB)
```
