"""Capability knowledge.nutrition: protein content, benefits, cooking and when to see a health worker, for any named food.

It reuses the consumer nutrition rules: ranges only, confidence capped at Medium, disease claims removed, values labelled as AI estimates.
It is not advice from a health practitioner, and the response says so.
"""
import re
import time
from fastapi import HTTPException
from backend.ai.llm import call_model
from backend.ai.normalize import _text, _text_list, parse_json_response
from backend.ai.normalize_consumer import CATEGORY_ALLERGEN, ESTIMATE_LABEL, GENERAL_ALLERGEN, HEALTH_CLAIM, _range, normalize_nutrition
from backend.ai.orchestrator import CapabilityResult
from backend.ai.prompts.nutrition_health import NUTRITION_HEALTH_SYSTEM, nutrition_health_prompt
from backend.ai.provenance import claim
from backend.ai.validators.safety import redact_in_object
from backend.core.config import BEDROCK_MODEL_ID
from backend.core.validation import clean_text
from backend.domains.catalogue.models import PROTEIN_CATEGORIES

NOT_MEDICAL_ADVICE = (
    "This is not advice from a health practitioner. It was written by AI from general knowledge. "
    "Ask a doctor, nutritionist or clinic health worker about your own diet."
)
# Always shown, whatever the model says.
BASELINE_HEALTH_WORKER = (
    "If you are pregnant or breastfeeding, feeding a baby or young child, have a food allergy, or have a long-term illness "
    "or special diet, ask a health worker before making this a regular part of meals."
)
BASELINE_COOKING_SAFETY = "Wash hands and equipment, cook thoroughly, and do not eat anything that looks, smells or tastes spoiled."
# Where a condition may be named legitimately (who should be careful), only claims that the food cures or treats are removed.
TREATMENT_CLAIM = re.compile(r"\b(cures?|cured|heals?|treats?|reverses?|prevents?)\b", re.IGNORECASE)
CACHE_SECONDS = 86400
MAX_CACHE = 500
_cache: dict[str, tuple[float, dict]] = {}


def clear_cache() -> None:
    _cache.clear()


def _no_treatment(items: list[str]) -> list[str]:
    return [i for i in items if not TREATMENT_CLAIM.search(i)]


def normalise(parsed) -> dict | None:
    base = normalize_nutrition(parsed)
    if base is None:
        return None
    category = parsed.get("category") if parsed.get("category") in PROTEIN_CATEGORIES else "other"
    forms = []
    for raw in parsed.get("protein_by_form") if isinstance(parsed.get("protein_by_form"), list) else []:
        if isinstance(raw, dict) and _text(raw.get("form")):
            value = _range(raw.get("protein_percent"), 100)
            if value:
                forms.append({"form": _text(raw["form"])[:80], "protein_percent": value})
    methods = []
    for raw in parsed.get("cooking_methods") if isinstance(parsed.get("cooking_methods"), list) else []:
        if isinstance(raw, dict) and _text(raw.get("method")) and not HEALTH_CLAIM.search(f"{raw.get('how', '')} {raw.get('tip', '')}"):
            methods.append({"method": _text(raw["method"])[:60], "how": _text(raw.get("how"))[:400], "tip": _text(raw.get("tip"))[:240]})
    allergen = CATEGORY_ALLERGEN.get(category, GENERAL_ALLERGEN)
    careful = _no_treatment(_text_list(parsed.get("who_should_be_careful")))
    worker = _no_treatment(_text_list(parsed.get("talk_to_a_health_worker")))
    quality = _text(parsed.get("protein_quality"))
    return {
        **{k: v for k, v in base.items() if k != "amino_acid_notes"},
        "category": category,
        "protein_quality": "" if HEALTH_CLAIM.search(quality) else quality[:400],
        "protein_by_form": forms[:4],
        "cooking_methods": methods[:4],
        "preparation_safety": ([BASELINE_COOKING_SAFETY] + _no_treatment(_text_list(parsed.get("preparation_safety"))))[:6],
        "who_should_be_careful": ([allergen] + [c for c in careful if c != allergen])[:6],
        "talk_to_a_health_worker": ([BASELINE_HEALTH_WORKER] + worker)[:6],
        "estimate_label": ESTIMATE_LABEL,
        "not_medical_advice": NOT_MEDICAL_ADVICE,
    }


def _claims(name: str, n: dict) -> list[dict]:
    p = n["protein_percent"]
    out = [claim(f"{name}: protein about {p['low']:g} to {p['high']:g}% ({n['basis'].replace('_', ' ')}), AI estimate.", "ai_generated", topic="protein_content")]
    out += [claim(t, "ai_generated", topic="nutritional_benefit") for t in n["nutritional_benefits"]]
    out += [claim(f"{m['method']}: {m['how']}", "ai_generated", topic="cooking") for m in n["cooking_methods"]]
    out += [claim(t, "ai_generated", topic="health_worker") for t in n["talk_to_a_health_worker"]]
    return out


async def run_nutrition_health(name: str, scientific_name: str | None) -> CapabilityResult:
    name = clean_text(name, field="Name", max_chars=160)
    scientific = clean_text(scientific_name or "", field="Scientific name", max_chars=160) or None
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Give the name of the food.")
    key = re.sub(r"\W+", " ", f"{name} {scientific or ''}").strip().lower()
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:  # the same food gives the same answer for a day, at no extra cost
        return CapabilityResult(payload={**hit[1], "cached": True}, claims=_claims(name, hit[1]["nutrition"]), tools_used=["cache"])
    answer = await call_model([{"text": nutrition_health_prompt(name, scientific)}], NUTRITION_HEALTH_SYSTEM, 2200)
    data = normalise(parse_json_response(answer))
    if data is None:
        raise HTTPException(status_code=502, detail="The nutrition information could not be produced. Please try again.")
    counter = [0]
    data = redact_in_object(data, counter)
    payload = {"success": True, "model": BEDROCK_MODEL_ID, "name": name, "scientific_name": scientific, "nutrition": data, "cached": False}
    if len(_cache) >= MAX_CACHE:
        _cache.pop(next(iter(_cache)))
    _cache[key] = (time.monotonic(), payload)
    flags = (["health_claim_removed"] if data["health_claims_removed"] else []) + (["unverified_dose_withheld"] if counter[0] else [])
    return CapabilityResult(payload=payload, claims=_claims(name, data), flags=flags, usage=getattr(answer, "usage", None),
                            validation={"health_claims_removed": data["health_claims_removed"], "doses_withheld": counter[0]})
