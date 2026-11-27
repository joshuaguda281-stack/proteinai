"""Input limits and text cleaning. Moved unchanged from main.py."""
import re

from fastapi import HTTPException

# Text input limits. Protein names are free text: they are never checked against a fixed list.
MAX_DESCRIPTION_CHARS = 4000
MIN_DESCRIPTION_CHARS = 10  # applies to text-only analysis
MAX_CONTEXT_CHARS = 200
MAX_QUESTION_CHARS = 2000
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(value, *, field, max_chars):
    """Strip control characters and surrounding whitespace, and enforce a maximum length."""
    text = _CONTROL_CHARS.sub("", value or "").strip()
    if len(text) > max_chars:
        raise HTTPException(
            status_code=400,
            detail=f"{field} is too long. Please keep it under {max_chars} characters.",
        )
    return text


def resolve_input_mode(has_image, has_text):
    if has_image and has_text:
        return "image_and_text"
    if has_image:
        return "image_only"
    if has_text:
        return "text_only"
    raise HTTPException(
        status_code=400,
        detail="Provide an image, a written description, or both.",
    )
