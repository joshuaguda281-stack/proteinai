"""Turn model output for nutrition and recipes into predictable, safe objects.

The server decides the label, caps the confidence, bounds the numbers and removes medical claims.
"""
import re

from backend.ai.normalize import _level, _text, _text_list

BASES = {"fresh_weight", "dry_matter", "as_sold"}
RANGE_LIMITS = {"protein_percent": 100, "energy_kcal_per_100g": 900, "fat_percent": 100, "carbohydrate_percent": 100, "fibre_percent": 100}

# Statements about preventing or treating disease are not allowed in benefits, whatever the model says.
HEALTH_CLAIM = re.compile(
    r"\b(cures?|cured|treats?|treating|treatment|heals?|prevents?|preventing|reverses?|detox\w*|"
    r"diabet\w*|cancer\w*|hiv|aids|hypertension|cholesterol|disease\w*|illness\w*|immune system|boosts? immunity)\b",
    re.IGNORECASE,
)

ESTIMATE_LABEL = "AI estimate, not a measured value. It does not come from a laboratory or a food-composition table."

# Fixed precautions added by the server. They are general, written by the developers, and not yet linked to a cited source.
BASELINE_SAFETY = [
    "Wash your hands and equipment, and cook thoroughly.",
    "Do not eat anything that looks, smells or tastes spoiled, or shows mould.",
]
CATEGORY_ALLERGEN = {
    "insect": "People allergic to shellfish or dust mites may also react to edible insects. If you are unsure, try a very small amount first or avoid them.",
    "fungi": "Only eat mushrooms from a source you trust. Never eat wild mushrooms unless an expert has identified them.",
    "legume": "Cook beans and pulses thoroughly. Undercooked beans can make you ill. Some people are allergic to legumes such as soy and groundnuts.",
    "plant_protein": "Check the label for allergens such as soy, gluten and nuts.",
    "algae": "Buy algae products from a source you trust. Quality and contamination vary between products.",
}
GENERAL_ALLERGEN = "If you have food allergies, check every ingredient and ask a health worker if you are unsure."
PRECAUTION_NOTE = "General precaution. It is not yet linked to a cited source."


def _number(value, upper):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if 0 <= value <= upper else None


def _range(value, upper):
    if not isinstance(value, dict):
        return None
    low, high = _number(value.get("low"), upper), _number(value.get("high"), upper)
    if low is None and high is None:
        return None
    if low is None:
        low = high
    if high is None:
        high = low
    if low > high:
        low, high = high, low
    return {"low": round(low, 1), "high": round(high, 1)}


def _strip_health_claims(items: list[str]) -> tuple[list[str], int]:
    kept = [item for item in items if not HEALTH_CLAIM.search(item)]
    return kept, len(items) - len(kept)


def normalize_nutrition(parsed) -> dict | None:
    """Returns None when the reply holds no usable numbers, so nothing made-up is stored."""
    if not isinstance(parsed, dict):
        return None
    ranges = {key: _range(parsed.get(key), limit) for key, limit in RANGE_LIMITS.items()}
    if ranges["protein_percent"] is None:
        return None
    basis = parsed.get("basis") if parsed.get("basis") in BASES else "unspecified"
    benefits, removed = _strip_health_claims(_text_list(parsed.get("nutritional_benefits")))
    nutrients, removed_n = _strip_health_claims(_text_list(parsed.get("key_nutrients")))
    confidence = _level(parsed.get("confidence"), {"low": "Low", "medium": "Medium", "high": "Medium"}, "Low")  # a claim of High is capped at Medium
    return {
        "basis": basis,
        **ranges,
        "key_nutrients": nutrients[:6],
        "amino_acid_notes": _text(parsed.get("amino_acid_notes")),
        "nutritional_benefits": benefits[:6],
        "cautions": _text_list(parsed.get("cautions"))[:6],
        "confidence": confidence,
        "estimate_note": _text(parsed.get("estimate_note")),
        "health_claims_removed": removed + removed_n,
    }


def normalize_recipe(parsed, category: str) -> dict | None:
    if not isinstance(parsed, dict) or not _text_list(parsed.get("steps")):
        return None
    ingredients = []
    for item in parsed.get("ingredients") or []:
        if isinstance(item, dict) and _text(item.get("item")):
            ingredients.append({"item": _text(item["item"]), "quantity": _text(item.get("quantity"))})
        elif isinstance(item, str) and item.strip():
            ingredients.append({"item": item.strip(), "quantity": ""})

    def minutes(value):
        return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1440 else None

    servings = parsed.get("servings")
    safety = BASELINE_SAFETY + [s for s in _text_list(parsed.get("safety_notes")) if s not in BASELINE_SAFETY]
    allergens = [CATEGORY_ALLERGEN.get(category, GENERAL_ALLERGEN)] + [
        a for a in _text_list(parsed.get("allergen_notes")) if a != CATEGORY_ALLERGEN.get(category)
    ]
    steps, _ = _strip_health_claims(_text_list(parsed.get("steps")))
    return {
        "title": _text(parsed.get("title"), "Recipe"),
        "description": _text(parsed.get("description")),
        "servings": int(servings) if isinstance(servings, (int, float)) and not isinstance(servings, bool) and 1 <= servings <= 50 else None,
        "prep_minutes": minutes(parsed.get("prep_minutes")),
        "cook_minutes": minutes(parsed.get("cook_minutes")),
        "ingredients": ingredients[:30],
        "steps": steps[:20],
        "preparation_notes": _text(parsed.get("preparation_notes")),
        "safety_notes": safety[:8],
        "allergen_notes": allergens[:6],
        "storage_tip": _text(parsed.get("storage_tip")),
        "serving_suggestion": _text(parsed.get("serving_suggestion")),
        "precaution_note": PRECAUTION_NOTE,
        "label": "AI-written recipe. It has not been tested by a cook.",
    }
