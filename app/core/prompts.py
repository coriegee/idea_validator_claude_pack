"""Repo-based prompt loader for Idea Validator V1.

Reads .md files from the prompts/ directory at the project root.
Files are read fresh on each call — no in-process cache — so edits take
effect without restarting the server.

Usage
-----
    from app.core.prompts import load_system, load_task

    system = load_system("research_agent")          # prompts/system/research_agent.md
    user   = load_task("validate_idea").format(     # prompts/tasks/validate_idea.md
                 idea=idea_text
             )
"""
from pathlib import Path

# Resolved once at import time. Layout: app/core/prompts.py → project root is 2 levels up.
_PROMPTS_DIR: Path = Path(__file__).parent.parent.parent / "prompts"


def load_prompt(category: str, name: str) -> str:
    """Return the text content of a prompt file.

    Args:
        category: Subdirectory under prompts/ — ``"system"`` or ``"tasks"``.
        name:     File stem without the ``.md`` extension.

    Returns:
        File content with leading/trailing whitespace stripped.

    Raises:
        FileNotFoundError: The requested prompt file does not exist.
    """
    path = _PROMPTS_DIR / category / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(
            f"Prompt file not found: {path}. "
            f"Available {category!r} prompts: "
            + ", ".join(p.stem for p in (_PROMPTS_DIR / category).glob("*.md"))
        )
    return path.read_text(encoding="utf-8").strip()


def load_system(name: str) -> str:
    """Shorthand: load prompts/system/{name}.md"""
    return load_prompt("system", name)


def load_task(name: str) -> str:
    """Shorthand: load prompts/tasks/{name}.md

    Task prompts are Python format strings. Call ``.format(**kwargs)``
    after loading to substitute idea/research/offer data.
    """
    return load_prompt("tasks", name)
