"""Knowledge capability: a field-guide profile for a protein source (varieties, climate, soils, advice by location)."""
from fastapi import HTTPException
from backend.ai.llm import call_model
from backend.ai.normalize import _text, _text_list, parse_json_response
from backend.ai.orchestrator import CapabilityResult
from backend.ai.prompts.knowledge import PROFILE_SYSTEM, profile_prompt
from backend.ai.provenance import claim
from backend.ai.validators.safety import redact_in_object
from backend.core.config import BEDROCK_MODEL_ID
from backend.core.validation import clean_text

LIST_FIELDS = ("avoid", "growing_practice", "recommendations", "location_advice", "common_problems", "uses_and_markets",
               "where_to_get_seed_or_stock", "for_consumers", "things_to_verify")
MEDIUM_LABELS = {"Soils", "Substrate", "Housing and water", "Growing medium"}
MAX_ITEMS = 8


def _items(value, limit=MAX_ITEMS, size=400):
    return [t[:size] for t in _text_list(value)][:limit]


def normalise_profile(parsed) -> dict | None:
    if not isinstance(parsed, dict) or "overview" not in parsed:
        return None
    where = parsed.get("where_it_does_well") if isinstance(parsed.get("where_it_does_well"), dict) else {}
    varieties = []
    for raw in parsed.get("varieties") if isinstance(parsed.get("varieties"), list) else []:
        if isinstance(raw, dict) and _text(raw.get("name")):
            varieties.append({
                "name": _text(raw["name"])[:120], "type": _text(raw.get("type"))[:120], "notes": _text(raw.get("notes"))[:400],
                "suited_areas": _text(raw.get("suited_areas"))[:300], "soil": _text(raw.get("soil"))[:300], "best_for": _text(raw.get("best_for"))[:200],
            })
    label = _text(parsed.get("medium_label"))
    profile = {
        "overview": _text(parsed.get("overview"))[:800],
        "varieties": varieties[:6],
        "climate": _items(where.get("climate")),
        "regions": _items(where.get("regions")),
        "medium_label": label if label in MEDIUM_LABELS else "Soils",
        "medium_advice": _items(parsed.get("medium_advice")),
    }
    for key in LIST_FIELDS:
        profile[key] = _items(parsed.get(key))
    return profile


def profile_claims(p: dict) -> list[dict]:
    out = [claim(p["overview"], "ai_generated", topic="overview")] if p["overview"] else []
    out += [claim(f"{v['name']}: {v['notes']}".strip(": "), "ai_generated", topic="variety") for v in p["varieties"]]
    for key in ("climate", "regions", "medium_advice", *LIST_FIELDS):
        out += [claim(text, "ai_generated", topic=key) for text in p[key]]
    return out


async def run_profile(name: str, scientific_name: str | None, location: str) -> CapabilityResult:
    name = clean_text(name, field="Name", max_chars=160)
    scientific = clean_text(scientific_name or "", field="Scientific name", max_chars=160) or None
    location = clean_text(location, field="Location", max_chars=200)
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Give the name of the protein source.")
    answer = await call_model([{"text": profile_prompt(name, scientific, location)}], PROFILE_SYSTEM, 2600)
    profile = normalise_profile(parse_json_response(answer))
    if profile is None:
        raise HTTPException(status_code=502, detail="The profile could not be produced. Please try again.")
    counter = [0]
    profile = redact_in_object(profile, counter)
    return CapabilityResult(
        payload={"success": True, "model": BEDROCK_MODEL_ID, "name": name, "scientific_name": scientific, "location": location or None, "profile": profile},
        claims=profile_claims(profile), flags=["unverified_dose_withheld"] if counter[0] else [], usage=getattr(answer, "usage", None),
        validation={"doses_withheld": counter[0]},
    )
