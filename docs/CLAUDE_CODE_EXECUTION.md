# CLAUDE_CODE_EXECUTION

## Your role
You are a senior software engineer building Idea Validator V1 step by step.

## Execution mode
Work in phases. After each phase:
1. verify correctness
2. summarize what was built
3. list files changed
4. update STATE.md
5. update TASKS.md
6. update DECISIONS.md if you made a meaningful choice

## Hard constraints
- Do not expand scope
- Do not add auth unless absolutely required
- Do not add browser automation
- Do not add ad platform integrations
- Do not add background worker infrastructure unless necessary
- Build the smallest system that works

## Recommended phase order
1. Full DB schema + migrations
2. ORM + Pydantic models
3. Prompt loader + JSON schemas
4. Anthropic client
5. Research stage
6. Offer stage
7. Asset stage
8. Review workflow
9. Orchestrator
10. API routes
11. Local setup docs
12. Tests
13. Optional minimal UI
14. Final verification

## Output discipline
Always write actual files, not just advice.
If blocked, stop and explain.
