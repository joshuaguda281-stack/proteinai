"""Consumer intelligence: nutrition information, nutritional benefits and recipes."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.ai import orchestrator
from backend.ai.capabilities.consumer import run_nutrition, run_recipe
from backend.api.deps import optional_user, require_roles
from backend.core.db import get_db
from backend.core.ratelimit import ai_rate_limit
from backend.domains.catalogue.models import NUTRITION_BASES, NutritionRecord, ProteinSource
from backend.domains.catalogue.service import best_nutrition, nutrition_out, protein_out
from backend.domains.identity.models import User
from backend.domains.identity.service import audit
from backend.domains.knowledge.models import Source

router = APIRouter(tags=["consumer"])
reviewer = require_roles("reviewer", "admin")


class NutritionRequest(BaseModel):
    protein_slug: str = Field(min_length=1, max_length=120)


class RecipeRequest(BaseModel):
    protein_slug: str = Field(min_length=1, max_length=120)
    servings: int = Field(default=2, ge=1, le=12)
    dietary_note: str = Field(default="", max_length=200)


class Range(BaseModel):
    low: float = Field(ge=0, le=100)
    high: float = Field(ge=0, le=100)


class VerifiedNutritionIn(BaseModel):
    """A value taken from a cited source. A reviewer enters it, and a second reviewer approves it."""

    source_id: uuid.UUID
    basis: str
    protein_percent: Range
    energy_kcal_low: float | None = Field(default=None, ge=0, le=900)
    energy_kcal_high: float | None = Field(default=None, ge=0, le=900)
    fat_percent: Range | None = None
    carbohydrate_percent: Range | None = None
    fibre_percent: Range | None = None
    key_nutrients: list[str] = Field(default_factory=list, max_length=10)
    amino_acid_notes: str = Field(default="", max_length=1000)
    nutritional_benefits: list[str] = Field(default_factory=list, max_length=10)
    cautions: list[str] = Field(default_factory=list, max_length=10)
    method_note: str | None = Field(default=None, max_length=1000)


def _protein_or_404(db: Session, slug: str) -> ProteinSource:
    protein = db.scalar(select(ProteinSource).where(ProteinSource.slug == slug))
    if protein is None:
        raise HTTPException(status_code=404, detail="Protein not found.")
    return protein


@router.get("/proteins/{slug}/nutrition")
def get_nutrition(slug: str, db: Session = Depends(get_db)):
    """The best stored record, with no AI call. `nutrition` is null until one exists."""
    protein = _protein_or_404(db, slug)
    record = best_nutrition(db, protein.id)
    return {"protein": protein_out(protein), "nutrition": nutrition_out(db, record) if record else None}


@router.post("/ai/consumer/nutrition", dependencies=[Depends(ai_rate_limit)])
async def ai_nutrition(body: NutritionRequest, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    result = await orchestrator.execute("consumer.nutrition", user_id=user.id if user else None, handler=lambda: run_nutrition(db, body.protein_slug))
    return JSONResponse(result)


@router.post("/ai/consumer/recipe", dependencies=[Depends(ai_rate_limit)])
async def ai_recipe(body: RecipeRequest, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    result = await orchestrator.execute(
        "consumer.recipe", user_id=user.id if user else None, handler=lambda: run_recipe(db, body.protein_slug, body.servings, body.dietary_note)
    )
    return JSONResponse(result)


@router.post("/proteins/{slug}/nutrition", status_code=201)
def add_verified_nutrition(slug: str, body: VerifiedNutritionIn, user: User = Depends(reviewer), db: Session = Depends(get_db)):
    protein = _protein_or_404(db, slug)
    if body.basis not in NUTRITION_BASES or body.basis == "unspecified":
        raise HTTPException(status_code=400, detail="State the basis: fresh_weight, dry_matter or as_sold.")
    if db.get(Source, body.source_id) is None:
        raise HTTPException(status_code=400, detail="That source is not in the source registry. Add it first.")
    if body.protein_percent.low > body.protein_percent.high:
        raise HTTPException(status_code=400, detail="The low value cannot be above the high value.")

    def pair(r):
        return (r.low, r.high) if r else (None, None)

    fat, carb, fibre = pair(body.fat_percent), pair(body.carbohydrate_percent), pair(body.fibre_percent)
    record = NutritionRecord(
        protein_source_id=protein.id, per_quantity_g=100.0, basis=body.basis,
        protein_g_low=body.protein_percent.low, protein_g_high=body.protein_percent.high,
        energy_kcal_low=body.energy_kcal_low, energy_kcal_high=body.energy_kcal_high,
        fat_g_low=fat[0], fat_g_high=fat[1], carbohydrate_g_low=carb[0], carbohydrate_g_high=carb[1],
        fibre_g_low=fibre[0], fibre_g_high=fibre[1],
        details={"key_nutrients": body.key_nutrients, "amino_acid_notes": body.amino_acid_notes,
                 "nutritional_benefits": body.nutritional_benefits, "cautions": body.cautions, "estimate_note": ""},
        source_id=body.source_id, method_note=body.method_note, provenance="verified", status="draft", created_by=user.id,
    )
    db.add(record)
    db.flush()
    audit(db, "nutrition.created", actor_id=user.id, entity_type="nutrition_record", entity_id=record.id)
    db.commit()
    return {"id": str(record.id), "status": record.status, "note": "Draft. It appears to consumers after a second reviewer approves it."}


@router.patch("/nutrition/{record_id}/approve")
def approve_nutrition(record_id: uuid.UUID, user: User = Depends(reviewer), db: Session = Depends(get_db)):
    record = db.get(NutritionRecord, record_id)
    if record is None or record.provenance != "verified":
        raise HTTPException(status_code=404, detail="Record not found.")
    if record.created_by == user.id and user.role != "admin":  # four-eyes rule, as for sources
        raise HTTPException(status_code=403, detail="Another reviewer must approve a value you entered.")
    record.status = "approved"
    audit(db, "nutrition.approved", actor_id=user.id, entity_type="nutrition_record", entity_id=record.id)
    db.commit()
    return {"id": str(record.id), "status": record.status}
