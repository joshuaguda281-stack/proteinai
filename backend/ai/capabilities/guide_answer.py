"""Capability guide.answer: the Farmer Guide. Moved from main.py."""
import logging

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.ai.claims import build_guidance_claims
from backend.ai.orchestrator import CapabilityResult
from backend.ai.validators.safety import GUIDE_SAFETY_ADDENDUM, redact_unverified_doses
from backend.core.config import BEDROCK_MODEL_ID
from backend.core.validation import MAX_CONTEXT_CHARS, MAX_QUESTION_CHARS, clean_text
from backend.integrations import bedrock as bedrock_integration

logger = logging.getLogger("proteinai")

# Appended after the original system text, which stays unchanged (see test_prompt_pins.py).
GUIDE_TOPICS_ADDENDUM = (
    "\n\nVARIETIES AND GROWING AREAS: If the question is about varieties, where a crop or protein does well, soils or climate, "
    "name well-known varieties only if you are sure they exist (prefer ones grown in East Africa). For each, say where it usually "
    "does well, the soil it prefers and what it is best for. Never invent variety names.\n"
    "NUTRITION: If the question is about nutrition or eating, give protein content only as an approximate range and say it is an "
    "estimate. Do not claim the food prevents, treats or cures any disease. Say when to ask a doctor, nutritionist or health worker."
)


async def run_guidance(question: str, protein_type: str, location: str, production_stage: str):
    question = clean_text(question, field="Question", max_chars=MAX_QUESTION_CHARS)
    protein_type = clean_text(protein_type, field="Protein type", max_chars=MAX_CONTEXT_CHARS)
    location = clean_text(location, field="Location", max_chars=MAX_CONTEXT_CHARS)
    production_stage = clean_text(production_stage, field="Production stage", max_chars=MAX_CONTEXT_CHARS)
    if len(question) < 5:
        raise HTTPException(status_code=400, detail="Please enter a more specific question.")
    prompt = f"""
Give practical, context-aware guidance for an African alternative-protein farmer or producer.
Protein/source: {protein_type or 'Not specified'}
Location: {location or 'Not specified'}
Production stage: {production_stage or 'Not specified'}
Question: {question}

Structure the answer with:
1. Direct answer
2. Step-by-step actions
3. Inputs or conditions needed
4. Common mistakes and risks
5. When to consult an extension officer, veterinarian, food scientist or laboratory

Do not fabricate local regulations, product labels, prices, or guaranteed yields. State assumptions.
Use accessible language and metric units. Keep the response useful and specific.
"""
    system = (
        "You are ProteinAI Farmer Guide, an evidence-conscious alternative protein production "
        "assistant for Africa. Be practical, safe and honest about uncertainty. Never recommend "
        "consuming visibly spoiled or potentially contaminated material."
    ) + GUIDE_SAFETY_ADDENDUM + GUIDE_TOPICS_ADDENDUM
    try:
        answer = await run_in_threadpool(
            bedrock_integration.call_bedrock, [{"text": prompt}], system_text=system, max_tokens=1300
        )
        guidance, withheld = redact_unverified_doses(str(answer))
        return CapabilityResult(
            payload={"success": True, "guidance": guidance, "model": BEDROCK_MODEL_ID},
            claims=build_guidance_claims(guidance),
            flags=["unverified_dose_withheld"] if withheld else [],
            usage=getattr(answer, "usage", None),
            validation={"doses_withheld": withheld},
        )
    except ClientError as exc:
        error = exc.response.get("Error", {})
        if error.get("Code") in {"AccessDeniedException", "UnauthorizedException"}:
            raise HTTPException(status_code=403, detail="The workshop role lacks permission to invoke this Bedrock model.")
        raise HTTPException(status_code=502, detail=f"Bedrock error: {error.get('Message', 'Request failed')}")
    except BotoCoreError:
        logger.exception("AWS SDK error")
        raise HTTPException(status_code=502, detail="Could not reach Amazon Bedrock. Please try again.")
