"""Field-guide profile and nutrition, health and cooking information for a protein source. Open to everyone and rate limited."""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from backend.ai import orchestrator
from backend.ai.capabilities.knowledge import run_profile
from backend.ai.capabilities.nutrition_health import run_nutrition_health
from backend.api.deps import optional_user
from backend.core.ratelimit import ai_rate_limit
from backend.domains.identity.models import User

router = APIRouter(tags=["knowledge"])


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    scientific_name: str | None = Field(default=None, max_length=160)
    location: str = Field(default="", max_length=200)


@router.post("/ai/knowledge/profile", dependencies=[Depends(ai_rate_limit)])
async def ai_profile(body: ProfileIn, user: User | None = Depends(optional_user)):
    result = await orchestrator.execute(
        "knowledge.profile", user_id=user.id if user else None, handler=lambda: run_profile(body.name, body.scientific_name, body.location)
    )
    return JSONResponse(result)


class NutritionIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    scientific_name: str | None = Field(default=None, max_length=160)


@router.post("/ai/knowledge/nutrition", dependencies=[Depends(ai_rate_limit)])
async def ai_nutrition_health(body: NutritionIn, user: User | None = Depends(optional_user)):
    """Protein content, benefits, cooking methods and when to see a health worker. An AI estimate, not health advice."""
    result = await orchestrator.execute(
        "knowledge.nutrition", user_id=user.id if user else None, handler=lambda: run_nutrition_health(body.name, body.scientific_name)
    )
    return JSONResponse(result)
