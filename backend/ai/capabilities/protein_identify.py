"""Capability protein.identify: image, text, or both. Moved from main.py."""
import logging

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.ai.claims import build_analysis_claims
from backend.ai.imaging import prepare_image
from backend.ai.normalize import normalize_analysis, parse_json_response
from backend.ai.orchestrator import CapabilityResult
from backend.ai.prompts.vision import (
    IMAGE_AND_TEXT_ADDENDUM,
    TEXT_ONLY_ADDENDUM,
    VISION_SYSTEM,
    build_analysis_prompt,
)
from backend.ai.validators.safety import redact_in_object
from backend.core.config import BEDROCK_MODEL_ID
from backend.core.validation import MAX_CONTEXT_CHARS, MAX_DESCRIPTION_CHARS, MIN_DESCRIPTION_CHARS, clean_text, resolve_input_mode
from backend.integrations import bedrock as bedrock_integration
from backend.integrations.bedrock import bedrock_http_error

logger = logging.getLogger("proteinai")


async def run_analysis(image, description, protein_context, location_context):
    """Shared implementation for /api/analyze and /api/analyze-image."""
    protein_context = clean_text(protein_context, field="Protein context", max_chars=MAX_CONTEXT_CHARS)
    location_context = clean_text(location_context, field="Location context", max_chars=MAX_CONTEXT_CHARS)
    description = clean_text(description, field="Description", max_chars=MAX_DESCRIPTION_CHARS)

    image_bytes = image_format = None
    if image is not None:
        raw = await image.read()
        # Some browsers send an empty file part when nothing was chosen: treat that as "no image".
        if raw or image.filename:
            image_bytes, image_format = prepare_image(raw)

    mode = resolve_input_mode(image_bytes is not None, bool(description))
    if mode == "text_only" and len(description) < MIN_DESCRIPTION_CHARS:
        raise HTTPException(
            status_code=400,
            detail=f"Please describe the sample in at least {MIN_DESCRIPTION_CHARS} characters.",
        )

    prompt = build_analysis_prompt(mode, protein_context, location_context, description)
    content = [{"text": prompt}]
    if image_bytes is not None:
        content.append({"image": {"format": image_format, "source": {"bytes": image_bytes}}})

    system_text = VISION_SYSTEM
    if mode == "text_only":
        system_text = VISION_SYSTEM + TEXT_ONLY_ADDENDUM
    elif mode == "image_and_text":
        system_text = VISION_SYSTEM + IMAGE_AND_TEXT_ADDENDUM

    try:
        # The Bedrock call blocks, so run it in a worker thread to keep the server responsive.
        answer = await run_in_threadpool(bedrock_integration.call_bedrock, content, system_text, 2000)
    except ClientError as exc:
        raise bedrock_http_error(exc)
    except BotoCoreError:
        logger.exception("AWS SDK error")
        raise HTTPException(
            status_code=502,
            detail="Could not reach Amazon Bedrock. Check the workshop connection and try again.",
        )

    analysis = normalize_analysis(parse_json_response(answer), mode)
    counter = [0]
    analysis = redact_in_object(analysis, counter)  # pesticide and fertiliser doses are withheld (no verified source yet)
    flags = ["unverified_dose_withheld"] if counter[0] else []
    if not analysis.get("structured", True):
        flags.append("unstructured_model_output")
    return CapabilityResult(
        payload={"success": True, "model": BEDROCK_MODEL_ID, "input_mode": mode, "analysis": analysis},
        claims=build_analysis_claims(analysis),
        flags=flags,
        input_mode=mode,
        usage=getattr(answer, "usage", None),
        validation={"doses_withheld": counter[0], "structured": analysis.get("structured", True)},
    )
