"""Parsing and normalising model output. Moved unchanged from main.py."""
import json

from backend.ai.prompts.vision import STANDARD_LIMITATIONS

DEFAULT_EXPERT_CONFIRMATION = (
    "Ask a qualified extension officer, veterinarian, entomologist or food-safety laboratory "
    "to assess the material if disease, contamination or food-safety concerns are suspected."
)

CONCERN_LEVELS = {"low": "Low", "moderate": "Moderate", "high": "High", "unclear": "Unclear"}
CONFIDENCE_LEVELS = {"low": "Low", "medium": "Medium", "high": "High"}


def parse_json_response(text):
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError:
                pass
    return {"raw_analysis": text}


def _text(value, default=""):
    return value.strip() if isinstance(value, str) and value.strip() else default


def _text_list(value):
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _level(value, allowed, default):
    return allowed.get(value.strip().lower(), default) if isinstance(value, str) else default


def _cap_confidence(value, ceiling):
    order = ["Low", "Medium", "High"]
    return order[min(order.index(value), order.index(ceiling))]


def normalize_analysis(parsed, mode):
    """Return a predictable analysis object whatever the model produced.

    The server, not the model, decides the input mode, the evidence basis and the
    standard limitations statement. In text-only mode it also guarantees that no
    observation is presented as visible and that confidence is never "High".
    """
    structured = isinstance(parsed, dict) and isinstance(parsed.get("identification"), dict)
    source = parsed if isinstance(parsed, dict) else {}
    ident = source.get("identification") if structured else {}

    identification = {
        "common_name": _text(ident.get("common_name"), "Unknown"),
        "scientific_name": _text(ident.get("scientific_name"), "Unknown"),
        "protein_category": _text(ident.get("protein_category"), "Not established"),
        "confidence": _level(ident.get("confidence"), CONFIDENCE_LEVELS, "Low"),
        "reasoning": _text(ident.get("reasoning")),
    }

    visible = _text_list(source.get("visible_observations"))
    reported = _text_list(source.get("user_reported_observations"))
    if mode == "text_only":
        # No image was examined, so nothing can be a visible observation.
        reported = reported + [item for item in visible if item not in reported]
        visible = []
        identification["confidence"] = _cap_confidence(identification["confidence"], "Medium")
    elif mode == "image_only":
        reported = []

    issues = []
    for item in source.get("potential_issues") or []:
        if not isinstance(item, dict):
            continue
        confidence = _level(item.get("confidence"), CONFIDENCE_LEVELS, "Low")
        if mode == "text_only":
            confidence = _cap_confidence(confidence, "Medium")
        issues.append({
            "issue": _text(item.get("issue"), "Possible concern"),
            "concern_level": _level(item.get("concern_level"), CONCERN_LEVELS, "Unclear"),
            "visual_evidence": _text(item.get("visual_evidence") or item.get("evidence")),
            "possible_explanations": _text_list(item.get("possible_explanations")),
            "confidence": confidence,
            "recommended_action": _text(item.get("recommended_action")),
        })

    result = {
        "input_mode": mode,
        "evidence_basis": {
            "image_analyzed": mode in ("image_only", "image_and_text"),
            "user_description_provided": mode in ("text_only", "image_and_text"),
        },
        "structured": structured,
        "identification": identification,
        "visible_observations": visible,
        "user_reported_observations": reported,
        "potential_issues": issues,
        "overall_assessment": _text(source.get("overall_assessment")),
        "immediate_actions": _text_list(source.get("immediate_actions")),
        "prevention_and_good_practice": _text_list(source.get("prevention_and_good_practice")),
        "expert_or_lab_confirmation": _text(
            source.get("expert_or_lab_confirmation"), DEFAULT_EXPERT_CONFIRMATION
        ),
        "limitations": _text(source.get("limitations")),
        "standard_limitations": STANDARD_LIMITATIONS[mode],
    }
    if not structured:
        raw = parsed.get("raw_analysis") if isinstance(parsed, dict) else None
        result["raw_analysis"] = raw if isinstance(raw, str) else ""
    return result
