"""JSON Schema loader for Idea Validator V1.

Loads JSON Schema files from the schemas/ directory at the project root.
Schemas are used by call_claude() to validate model output before it is
persisted.

Usage
-----
    from app.core.schemas import load_schema

    schema = load_schema("research_output")   # schemas/research_output.json
    data   = call_claude(system, user, schema=schema)

Available schemas
-----------------
    research_output  — IdeaResearch fields returned by the research stage
    offer_output     — Offer fields returned by the offer stage
    asset_output     — Composite asset bundle returned by the asset stage
    judgment_output  — Judgment fields returned by the judge stage
"""
import json
from pathlib import Path

# Two levels up from app/core/ → project root → schemas/
_SCHEMAS_DIR: Path = Path(__file__).parent.parent.parent / "schemas"


def load_schema(name: str) -> dict:
    """Return the parsed JSON Schema dict for the given schema name.

    Args:
        name: File stem without the ``.json`` extension.

    Returns:
        Parsed dict suitable for passing to ``jsonschema.validate()`` or
        ``call_claude(..., schema=...)``.

    Raises:
        FileNotFoundError: The requested schema file does not exist.
    """
    path = _SCHEMAS_DIR / f"{name}.json"
    if not path.is_file():
        raise FileNotFoundError(
            f"Schema file not found: {path}. "
            f"Available schemas: "
            + ", ".join(p.stem for p in _SCHEMAS_DIR.glob("*.json"))
        )
    return json.loads(path.read_text(encoding="utf-8"))
