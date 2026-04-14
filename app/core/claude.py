"""Anthropic Claude client wrapper for Idea Validator V1.

Provides a single `call_claude()` entry point that:
- Calls the Messages API synchronously (consistent with sync SQLAlchemy sessions)
- Expects the model to return a JSON object (all system prompts instruct this)
- Strips markdown code fences the model sometimes adds
- Retries up to max_retries times:
    - Transient API errors (rate limit, server error, connection error): with backoff
    - JSON parse errors: immediate retry
    - JSON schema validation errors: immediate retry
- Raises RuntimeError after all retries are exhausted
"""
import json
import logging
import time
from typing import Any

import anthropic
import jsonschema

from app.core.config import settings

logger = logging.getLogger(__name__)

# Module-level singleton — created on first call to get_client()
_client: anthropic.Anthropic | None = None


def get_client() -> anthropic.Anthropic:
    """Return (and lazily create) the shared Anthropic client."""
    global _client
    if _client is None:
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not configured")
        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    return _client


def _strip_fences(text: str) -> str:
    """Remove markdown code fences that the model sometimes wraps output in.

    Handles:
        ```json\\n{...}\\n```
        ```\\n{...}\\n```
    """
    text = text.strip()
    if not text.startswith("```"):
        return text
    lines = text.splitlines()
    # Drop the opening fence line (e.g. "```json")
    inner = lines[1:] if len(lines) > 1 else lines
    # Drop the closing fence line if present
    if inner and inner[-1].strip() == "```":
        inner = inner[:-1]
    return "\n".join(inner).strip()


def call_claude(
    system_prompt: str,
    user_prompt: str,
    schema: dict[str, Any] | None = None,
    max_retries: int = 3,
    max_tokens: int = 4096,
) -> dict[str, Any]:
    """Call Claude and return a validated JSON dict.

    Args:
        system_prompt: The system-role prompt (loaded from prompts/).
        user_prompt:   The user-role prompt with idea/context details.
        schema:        Optional JSON Schema dict to validate the response against.
        max_retries:   Maximum number of attempts before raising.
        max_tokens:    Max tokens in the model response.

    Returns:
        Parsed JSON dict from the model response.

    Raises:
        RuntimeError: All retries exhausted.
        RuntimeError: ANTHROPIC_API_KEY not configured.
    """
    client = get_client()
    last_error: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            response = client.messages.create(
                model=settings.anthropic_model,
                max_tokens=max_tokens,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )

            raw = _strip_fences(response.content[0].text)
            data = json.loads(raw)

            if schema is not None:
                jsonschema.validate(instance=data, schema=schema)

            return data

        except (
            anthropic.RateLimitError,
            anthropic.InternalServerError,
            anthropic.APIConnectionError,
        ) as exc:
            last_error = exc
            wait = 2 ** (attempt - 1)  # 1 s, 2 s, 4 s
            logger.warning(
                "Claude API error on attempt %d/%d: %s — retrying in %ds",
                attempt,
                max_retries,
                exc,
                wait,
            )
            if attempt < max_retries:
                time.sleep(wait)

        except json.JSONDecodeError as exc:
            last_error = exc
            logger.warning(
                "JSON parse error on attempt %d/%d: %s",
                attempt,
                max_retries,
                exc,
            )
            # No sleep — parse failures are retried immediately

        except jsonschema.ValidationError as exc:
            last_error = exc
            logger.warning(
                "Schema validation error on attempt %d/%d: %s",
                attempt,
                max_retries,
                exc.message,
            )
            # No sleep — schema errors are retried immediately

    raise RuntimeError(
        f"Claude call failed after {max_retries} attempts. "
        f"Last error: {type(last_error).__name__}: {last_error}"
    )
