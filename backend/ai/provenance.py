"""The six trust labels (architecture.md section 3). The server assigns them, never the model."""
from backend.core.db import PROVENANCE_VALUES  # verified, image_observation, user_submitted, computed, ai_generated, demo

NO_SOURCES_NOTE = (
    "No supporting sources were retrieved for this answer. Statements are observations or AI suggestions, "
    "not verified facts."
)


def claim(text: str, provenance: str, **extra) -> dict:
    if provenance not in PROVENANCE_VALUES:
        raise ValueError(f"Unknown provenance label: {provenance}")
    return {"text": text, "provenance": provenance, **extra}


def evidence(passage_ids: list | None = None) -> dict:
    ids = list(passage_ids or [])
    return {"passages_retrieved": len(ids), "passage_ids": ids, "note": None if ids else NO_SOURCES_NOTE}
