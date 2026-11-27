"""The original ProteinAI endpoints. Request fields and response shapes are unchanged.

Responses gain extra fields (run_id, capability, claims, evidence, flags). None are removed.
Mounted at /api (as before) and at /api/v1. Anonymous use stays open, with rate limits.
"""
import uuid

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse

from backend.ai import orchestrator
from backend.ai.capabilities.guide_answer import run_guidance
from backend.ai.capabilities.protein_identify import run_analysis
from backend.core.config import AWS_REGION, BEDROCK_MODEL_ID
from backend.core.ratelimit import ai_rate_limit, bearer_claims

router = APIRouter()


def _user_id(request: Request):
    """The signed-in user's id if there is a valid token, without touching the database."""
    claims = bearer_claims(request)
    try:
        return uuid.UUID(str(claims["sub"])) if claims else None
    except ValueError:
        return None


@router.get("/health")
def health():
    return {
        "status": "ok",
        "service": "ProteinAI API",
        "region": AWS_REGION,
        "model": BEDROCK_MODEL_ID,
    }


@router.post("/analyze", dependencies=[Depends(ai_rate_limit)])
async def analyze(
    request: Request,
    image: UploadFile | None = File(default=None),
    description: str = Form(default=""),
    protein_context: str = Form(default=""),
    location_context: str = Form(default=""),
):
    """Analyse an image, a written description, or both. The mode is inferred from what is sent."""
    body = await orchestrator.execute(
        "protein.identify", user_id=_user_id(request),
        handler=lambda: run_analysis(image, description, protein_context, location_context),
    )
    return JSONResponse(body)


@router.post("/analyze-image", dependencies=[Depends(ai_rate_limit)])
async def analyze_image(
    request: Request,
    image: UploadFile = File(...),
    protein_context: str = Form(default=""),
    location_context: str = Form(default=""),
    description: str = Form(default=""),
):
    """Original image endpoint. Same request fields as before, plus an optional description."""
    body = await orchestrator.execute(
        "protein.identify", user_id=_user_id(request),
        handler=lambda: run_analysis(image, description, protein_context, location_context),
    )
    return JSONResponse(body)


@router.post("/farmer-guidance", dependencies=[Depends(ai_rate_limit)])
async def farmer_guidance(
    request: Request,
    question: str = Form(...),
    protein_type: str = Form(default=""),
    location: str = Form(default=""),
    production_stage: str = Form(default=""),
):
    return await orchestrator.execute(
        "guide.answer", user_id=_user_id(request),
        handler=lambda: run_guidance(question, protein_type, location, production_stage),
    )
