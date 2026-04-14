# Idea Validator V1 — Verification Runbook

End-to-end checklist for verifying the system works locally from a clean start.
Run through the steps in order. Each section has an expected result; stop and
diagnose if you see anything different.

---

## 1. Pre-flight

### 1.1 Python version

```bash
python --version
```

Expected: `Python 3.11.x` or higher. If not, install Python 3.11+ before continuing.

### 1.2 Virtual environment

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Expected: dependencies install without error. Verify:

```bash
python -c "import fastapi, sqlalchemy, anthropic, jsonschema; print('OK')"
```

### 1.3 Environment file

```bash
cp .env.example .env
```

Open `.env` and set the two required values:

```
DATABASE_URL=postgresql+psycopg://user:pass@host:port/dbname
ANTHROPIC_API_KEY=sk-ant-...
```

Leave `ANTHROPIC_MODEL=claude-sonnet-4-6` and `LOG_LEVEL=INFO` as-is for the
first run.

### 1.4 Database connectivity

```bash
psql "$DATABASE_URL" -c "SELECT 1;"
```

Expected: `?column? = 1`. If this fails, check the host, port, credentials,
and that the database exists.

> **Supabase users:** use the Session pooler connection string from
> Settings → Database → Connection string → URI, and replace `postgresql://`
> with `postgresql+psycopg://`.

---

## 2. Apply the migration

```bash
psql "$DATABASE_URL" -f sql/001_init.sql
```

Expected: output ending with lines like:

```
CREATE TABLE
CREATE TABLE
...
CREATE TRIGGER
```

No errors. The migration is idempotent (`IF NOT EXISTS` / `CREATE OR REPLACE`)
so it is safe to re-run.

Verify the tables were created:

```bash
psql "$DATABASE_URL" -c "\dt"
```

Expected: 8 tables — `assets`, `experiments`, `human_reviews`, `idea_research`,
`ideas`, `judgments`, `metrics`, `offers`.

---

## 3. Unit tests (no DB or API key needed)

```bash
pytest
```

Expected:

```
49 passed, 4 skipped
```

The 4 skipped tests are integration tests that require a live DB and API key
(they are verified in step 6). If any unit test fails here, stop and fix it
before proceeding.

---

## 4. Start the server

```bash
uvicorn app.api.main:app --reload
```

Expected log output includes:

```
INFO:     Uvicorn running on http://127.0.0.1:8000
INFO:     Application startup complete.
```

### 4.1 Health check

```bash
curl -s http://localhost:8000/health
```

Expected:

```json
{"status": "ok"}
```

### 4.2 Interactive docs

Open `http://localhost:8000/docs` in a browser. You should see the Swagger UI
with all 9 routes listed under their path groups.

---

## 5. Manual end-to-end walkthrough

Keep `uvicorn` running in one terminal. Run the curl commands in a second
terminal.

### 5.1 Create an idea

```bash
curl -s -X POST http://localhost:8000/ideas \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Freelance invoice tracker",
    "raw_description": "A lightweight tool that helps freelancers track unpaid invoices and send automated payment reminders by email."
  }' | python -m json.tool
```

Expected: HTTP 201 with a body like:

```json
{
    "id": "<uuid>",
    "title": "Freelance invoice tracker",
    "raw_description": "...",
    "source": "manual",
    "status": "new",
    "created_at": "...",
    "updated_at": "..."
}
```

Save the `id` value — it is used in every subsequent step:

```bash
IDEA_ID=<paste-id-here>
```

### 5.2 Fetch the idea

```bash
curl -s http://localhost:8000/ideas/$IDEA_ID | python -m json.tool
```

Expected: same object, `status` = `"new"`.

### 5.3 Trigger validation

```bash
curl -s -X POST http://localhost:8000/ideas/$IDEA_ID/validate | python -m json.tool
```

This call is **synchronous** and runs all three Claude stages in sequence. It
will take 30–90 seconds. Watch the uvicorn log for stage progress messages.

Expected response:

```json
{"message": "Validation complete. N asset(s) ready for review."}
```

where N is typically 8–12.

If you see a 400 error, check the uvicorn log for the Python traceback. Common
causes: invalid API key, rate limit, network error.

### 5.4 Check idea status

```bash
curl -s http://localhost:8000/ideas/$IDEA_ID | python -m json.tool
```

Expected: `"status": "ready_for_review"`.

### 5.5 Inspect research

```bash
curl -s http://localhost:8000/ideas/$IDEA_ID/research | python -m json.tool
```

Expected: a single object with `audience`, `pain_points` (array),
`alternatives`, `buying_triggers`, `risks`, `evidence_summary`.

### 5.6 Inspect the offer

```bash
curl -s http://localhost:8000/ideas/$IDEA_ID/offers | python -m json.tool
```

Expected: an array with one offer object containing `headline`, `cta`,
`manual_delivery_plan`, and optionally `subheadline` and `price_gbp`.

### 5.7 Inspect assets

```bash
curl -s http://localhost:8000/ideas/$IDEA_ID/assets | python -m json.tool
```

Expected: an array of assets. Verify at least one of each type is present:
`landing_page`, `outreach_message`, `faq_item`, `survey_question`.

All assets should have `"status": "pending"`.

### 5.8 List pending reviews

```bash
curl -s http://localhost:8000/reviews/pending | python -m json.tool
```

Expected: an array of `HumanReview` objects matching the number of assets
above. Save one `id` for approval and another for rejection:

```bash
APPROVE_ID=<first-review-id>
REJECT_ID=<second-review-id>
```

### 5.9 Approve a review

```bash
curl -s -X POST http://localhost:8000/reviews/$APPROVE_ID/approve \
  -H "Content-Type: application/json" \
  -d '{"reviewer_notes": "Landing page looks strong"}' | python -m json.tool
```

Expected: the review object with `"status": "approved"` and `decided_at` set.

Verify the corresponding asset was also updated:

```bash
curl -s http://localhost:8000/ideas/$IDEA_ID/assets | python -m json.tool | grep -A2 '"approved"'
```

### 5.10 Reject a review

```bash
curl -s -X POST http://localhost:8000/reviews/$REJECT_ID/reject \
  -H "Content-Type: application/json" \
  -d '{"reviewer_notes": "Too generic, rewrite needed"}' | python -m json.tool
```

Expected: review with `"status": "rejected"`.

### 5.11 Confirm pending list shrinks

```bash
curl -s http://localhost:8000/reviews/pending | python -m json.tool
```

Expected: two fewer items than after step 5.8 (the ones you decided are gone).

---

## 6. Integration tests

With the server **stopped** (Ctrl-C), run the integration test suite:

```bash
DATABASE_URL="$(grep DATABASE_URL .env | cut -d= -f2-)" \
ANTHROPIC_API_KEY="$(grep ANTHROPIC_API_KEY .env | cut -d= -f2-)" \
pytest -m integration -v
```

Expected:

```
4 passed
```

These tests create a real idea, run the full pipeline, and approve/reject
reviews against a live DB. They take 30–120 seconds.

---

## 7. Troubleshooting

### Idea stuck in a non-`new` status

If a validation run failed mid-way, the idea will be in `status='failed'`
(or another intermediate state). To re-run it, reset the status directly in
the database:

```sql
UPDATE ideas SET status = 'new' WHERE id = '<idea-uuid>';
```

Then call `POST /ideas/<id>/validate` again.

### Claude returns a 400 / schema validation error in the logs

The model returned JSON that didn't match the expected schema. The stage
retries up to 3 times automatically. If all retries fail, the idea status
is set to `'failed'`. Check the uvicorn log for the exact validation error
message, then inspect `schemas/<stage>_output.json` and the corresponding
`prompts/tasks/<stage>.md` to ensure the schema and prompt are aligned.

### `ANTHROPIC_API_KEY is not configured` on server start

The server reads `.env` via `python-dotenv`. Make sure:
1. `.env` exists in the project root (not just `.env.example`).
2. `ANTHROPIC_API_KEY` is set to a real key (not the placeholder).
3. The venv is activated and `python-dotenv` is installed.

### `DATABASE_URL is not configured` on first DB call

Same as above — check `.env` exists and `DATABASE_URL` is set correctly.
The error only fires on the first request that touches the DB (not on server
startup), so the health check will pass even with an empty `DATABASE_URL`.

### Port 8000 already in use

```bash
uvicorn app.api.main:app --reload --port 8001
```

Update your curl commands to use `localhost:8001`.

---

## 8. Verification complete

If you reach this point with all steps passing, V1 is verified end-to-end:

- [x] Migration applied, all 8 tables present
- [x] Unit tests: 49 passed, 4 skipped
- [x] Server starts and `/health` returns `{"status": "ok"}`
- [x] Idea created, validated (research + offer + assets persisted)
- [x] Assets reviewed (approve + reject, status synced on both review and asset)
- [x] Pending list updates correctly after decisions
- [x] Integration tests: 4 passed

The system is ready for real idea validation.
