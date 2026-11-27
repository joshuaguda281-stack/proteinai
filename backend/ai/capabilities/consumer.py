"""Consumer capabilities: nutrition information (with benefits) and recipes."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.ai.llm import call_model
from backend.ai.normalize import parse_json_response
from backend.ai.normalize_consumer import ESTIMATE_LABEL, normalize_nutrition, normalize_recipe
from backend.ai.orchestrator import CapabilityResult
from backend.ai.prompts.consumer import NUTRITION_SYSTEM, RECIPE_SYSTEM, nutrition_prompt, recipe_prompt
from backend.ai.provenance import claim
from backend.core.config import BEDROCK_MODEL_ID
from backend.core.validation import clean_text
from backend.domains.catalogue.models import NutritionRecord, ProteinSource
from backend.domains.catalogue.service import best_nutrition, nutrition_out, protein_out

BASIS_WORDS = {"fresh_weight": "fresh weight", "dry_matter": "dry weight", "as_sold": "weight as sold", "unspecified": "weight (basis not stated)"}


def _protein(db: Session, slug: str) -> ProteinSource:
    protein = db.scalar(select(ProteinSource).where(ProteinSource.slug == slug))
    if protein is None:
        raise HTTPException(status_code=404, detail="Protein not found.")
    return protein


def _range_text(value, unit=""):
    if not value:
        return None
    low, high = value["low"], value["high"]
    return f"{low:g}{unit}" if low == high else f"{low:g} to {high:g}{unit}"


def nutrition_claims(n: dict) -> list[dict]:
    verified = n["provenance"] == "verified"
    label = "verified" if verified else "ai_generated"
    extra = {"citations": [{"source_id": n["source"]["id"]}]} if verified and n.get("source") else {}
    claims = []
    protein = _range_text(n["protein_percent"], "%")
    if protein:
        text = f"Protein: {protein} of the {BASIS_WORDS.get(n['basis'], 'weight')}" + ("" if verified else " (AI estimate)") + "."
        claims.append(claim(text, label, topic="protein_content", confidence=n.get("confidence"), **extra))
    energy = _range_text(n["energy_kcal"])
    if energy:
        claims.append(claim(f"Energy: about {energy} kcal per 100 g" + ("" if verified else " (AI estimate)") + ".", label, topic="energy", **extra))
    for text in n["nutritional_benefits"]:
        claims.append(claim(text, label, topic="nutritional_benefit", **extra))
    for text in n["key_nutrients"]:
        claims.append(claim(text, label, topic="nutrient", **extra))
    for text in n["cautions"]:
        claims.append(claim(text, "ai_generated", topic="caution"))
    return claims


async def run_nutrition(db: Session, slug: str) -> CapabilityResult:
    protein = _protein(db, slug)
    existing = best_nutrition(db, protein.id)
    if existing is not None:  # a stored record (verified or an earlier estimate): no new AI call, same answer for everyone
        n = nutrition_out(db, existing)
        passage_ids = [n["source"]["id"]] if n["source"] else []
        return CapabilityResult(payload={"success": True, "protein": protein_out(protein), "nutrition": n, "cached": True},
                                claims=nutrition_claims(n), passage_ids=passage_ids, tools_used=["nutrition_lookup"])

    answer = await call_model([{"text": nutrition_prompt(protein.common_name, protein.scientific_name, protein.category)}], NUTRITION_SYSTEM, 1200)
    data = normalize_nutrition(parse_json_response(answer))
    if data is None:
        raise HTTPException(status_code=502, detail="The nutrition estimate could not be produced. Please try again.")

    def bound(key, side):
        value = data.get(key)
        return value[side] if value else None

    record = NutritionRecord(
        protein_source_id=protein.id, per_quantity_g=100.0, basis=data["basis"],
        protein_g_low=bound("protein_percent", "low"), protein_g_high=bound("protein_percent", "high"),
        energy_kcal_low=bound("energy_kcal_per_100g", "low"), energy_kcal_high=bound("energy_kcal_per_100g", "high"),
        fat_g_low=bound("fat_percent", "low"), fat_g_high=bound("fat_percent", "high"),
        carbohydrate_g_low=bound("carbohydrate_percent", "low"), carbohydrate_g_high=bound("carbohydrate_percent", "high"),
        fibre_g_low=bound("fibre_percent", "low"), fibre_g_high=bound("fibre_percent", "high"),
        details={k: data[k] for k in ("key_nutrients", "amino_acid_notes", "nutritional_benefits", "cautions", "estimate_note")},
        method_note=ESTIMATE_LABEL, confidence=data["confidence"], provenance="ai_generated", status="draft",
    )
    db.add(record)
    db.commit()
    n = nutrition_out(db, record)
    flags = ["health_claim_removed"] if data["health_claims_removed"] else []
    return CapabilityResult(
        payload={"success": True, "protein": protein_out(protein), "nutrition": n, "cached": False, "model": BEDROCK_MODEL_ID},
        claims=nutrition_claims(n), flags=flags, usage=getattr(answer, "usage", None),
        validation={"health_claims_removed": data["health_claims_removed"]},
    )


async def run_recipe(db: Session, slug: str, servings: int, dietary_note: str) -> CapabilityResult:
    protein = _protein(db, slug)
    note = clean_text(dietary_note, field="Dietary note", max_chars=200)
    servings = max(1, min(12, int(servings)))
    answer = await call_model(
        [{"text": recipe_prompt(protein.common_name, protein.scientific_name, protein.category, servings, note)}], RECIPE_SYSTEM, 1800
    )
    recipe = normalize_recipe(parse_json_response(answer), protein.category)
    if recipe is None:
        raise HTTPException(status_code=502, detail="The recipe could not be produced. Please try again.")
    claims = [claim(f"Recipe: {recipe['title']}.", "ai_generated", topic="recipe")]
    claims += [claim(step, "ai_generated", topic="recipe_step") for step in recipe["steps"]]
    claims += [claim(text, "ai_generated", topic="precaution") for text in recipe["safety_notes"] + recipe["allergen_notes"]]
    return CapabilityResult(
        payload={"success": True, "protein": protein_out(protein), "recipe": recipe, "model": BEDROCK_MODEL_ID},
        claims=claims, usage=getattr(answer, "usage", None),
    )
