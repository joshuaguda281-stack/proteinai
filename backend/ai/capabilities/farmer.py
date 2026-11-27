"""Farmer capabilities: land planning (farmer.plan) and cost explanation (farmer.cost)."""
import re

from fastapi import HTTPException

from backend.ai.llm import call_model
from backend.ai.normalize import _text, _text_list, parse_json_response
from backend.ai.orchestrator import CapabilityResult
from backend.ai.prompts.farmer import COST_SYSTEM, PLAN_SYSTEM, cost_prompt, plan_prompt
from backend.ai.provenance import claim
from backend.ai.tools.area_allocator import AllocationError, Enterprise, allocate_area, from_centi
from backend.ai.validators.numbers import unsupported_numbers
from backend.ai.validators.safety import redact_in_object
from backend.core.config import BEDROCK_MODEL_ID
from backend.domains.catalogue.models import PROTEIN_CATEGORIES

MAX_ENTERPRISES = 6


def _clean_list(items, support_text: str, dropped: list) -> list[str]:
    """Keep only statements whose numbers all appear in the data the model was given. Drop the rest."""
    kept = []
    for item in items:
        if unsupported_numbers(item, support_text):
            dropped.append(item)
        else:
            kept.append(item)
    return kept


def normalise_plan(parsed, names: list[str], support_text: str) -> tuple[list[dict], dict, list]:
    """Returns (enterprises, notes, dropped statements). Enterprise names the farmer gave are always kept, in order."""
    if not isinstance(parsed, dict) or not isinstance(parsed.get("enterprises"), list):
        raise HTTPException(status_code=502, detail="The plan could not be produced. Please try again.")
    dropped: list = []
    by_name = {}
    ordered = []
    for raw in parsed["enterprises"]:
        if not isinstance(raw, dict) or not _text(raw.get("name")):
            continue
        priority = raw.get("priority")
        priority = int(priority) if isinstance(priority, (int, float)) and not isinstance(priority, bool) and 1 <= priority <= 5 else 3
        entry = {
            "name": _text(raw["name"])[:160],
            "category": raw.get("category") if raw.get("category") in PROTEIN_CATEGORIES else "other",
            "priority": priority,
            "why": _clean_list([_text(raw.get("why"))], support_text, dropped)[0:1],
            "considerations": _clean_list(_text_list(raw.get("considerations")), support_text, dropped)[:5],
            "things_to_check": _clean_list(_text_list(raw.get("things_to_check")), support_text, dropped)[:5],
            "risks": _clean_list(_text_list(raw.get("risks")), support_text, dropped)[:4],
        }
        entry["why"] = entry["why"][0] if entry["why"] else ""
        by_name[re.sub(r"\W+", "", entry["name"]).lower()] = entry
        ordered.append(entry)

    if names:
        enterprises = []
        for index, name in enumerate(names):
            match = by_name.get(re.sub(r"\W+", "", name).lower()) or (ordered[index] if index < len(ordered) else None)
            base = match or {"category": "other", "priority": 3, "why": "", "considerations": [], "things_to_check": [], "risks": []}
            enterprises.append({**base, "name": name})  # the farmer's own name always wins
    else:
        enterprises = ordered[:4]
    if not enterprises:
        raise HTTPException(status_code=502, detail="The plan could not be produced. Please try again.")
    notes = {
        "reserve_note": (_clean_list([_text(parsed.get("reserve_note"))], support_text, dropped) or [""])[0],
        "overall_note": (_clean_list([_text(parsed.get("overall_note"))], support_text, dropped) or [""])[0],
    }
    return enterprises, notes, dropped


async def run_plan(*, total_centi: int, unit: str, county: str | None, goals: str, water: str, labour: str, budget: str,
                   reserve_percent: float, names: list[str]) -> CapabilityResult:
    if len(names) > MAX_ENTERPRISES:
        raise HTTPException(status_code=400, detail=f"Choose up to {MAX_ENTERPRISES} enterprises.")
    total_text = f"{from_centi(total_centi):g} {unit}"
    reserve_text = f"{reserve_percent:g} percent"
    prompt = plan_prompt(total=total_text, county=county, goals=goals, water=water, labour=labour, budget=budget, reserve=reserve_text, names=names)
    answer = await call_model([{"text": prompt}], PLAN_SYSTEM, 2200)
    enterprises, notes, dropped = normalise_plan(parse_json_response(answer), names, prompt)

    counter = [0]
    enterprises = redact_in_object(enterprises, counter)
    try:
        allocation = allocate_area(from_centi(total_centi), reserve_percent, [Enterprise(e["name"], float(e["priority"])) for e in enterprises])
    except AllocationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    plots = {p["key"]: p["area_centi"] for p in allocation["plots"]}
    claims = []
    for e in enterprises:
        area = from_centi(plots[e["name"]])
        claims.append(claim(f"{e['name']}: {area:g} {unit} of {total_text}, from priority {e['priority']}.", "computed", topic="allocation",
                            inputs={"priority": e["priority"], "total": total_text, "reserve_percent": reserve_percent}))
        for text in ([e["why"]] if e["why"] else []) + e["considerations"] + e["things_to_check"] + e["risks"]:
            claims.append(claim(f"{e['name']}: {text}", "ai_generated", topic="plan_note"))
    flags = []
    if dropped:
        flags.append("unsupported_number_removed")
    if counter[0]:
        flags.append("unverified_dose_withheld")
    return CapabilityResult(
        payload={"success": True, "model": BEDROCK_MODEL_ID, "enterprises": enterprises, "notes": notes,
                 "allocation": {"total_centi": allocation["total_centi"], "reserve_centi": allocation["reserve_centi"], "unit": unit, "plots": allocation["plots"]}},
        claims=claims, flags=flags, usage=getattr(answer, "usage", None), tools_used=["area_allocator"],
        validation={"statements_removed": len(dropped), "doses_withheld": counter[0]},
    )


def _money(minor) -> str:
    return "not available" if minor is None else f"{minor / 100:.2f}"


def summary_text(plan_name: str, rows: list[dict], totals: dict) -> str:
    """The calculation results as plain text. This text is also the only source of numbers the explanation may use."""
    lines = [f"Plan: {plan_name}"]
    for r in rows:
        s = r["summary"]
        lines.append(
            f"Enterprise: {r['label']}. Area: {r['area']:g} {r['unit']}. Total cost: {_money(s['total_cost_minor'])} KES. "
            f"Cost by category: {', '.join(f'{k} {_money(v)}' for k, v in s['cost_by_category'].items()) or 'none entered'}. "
            f"Expected total yield: {s['total_yield'] if s['total_yield'] is not None else 'not entered'}. "
            f"Revenue: {_money(s['revenue_minor'])} KES. Margin: {_money(s['margin_minor'])} KES. "
            f"Break-even price per yield unit: {_money(s['break_even_price_minor'])} KES."
        )
    lines.append(f"All enterprises. Total cost: {_money(totals['total_cost_minor'])} KES. Revenue: {_money(totals['revenue_minor'])} KES. "
                 f"Margin: {_money(totals['margin_minor'])} KES. Complete: {'yes' if totals['complete'] else 'no'}.")
    return "\n".join(lines)


async def run_cost_explanation(plan_name: str, rows: list[dict], totals: dict) -> CapabilityResult:
    data = summary_text(plan_name, rows, totals)
    prompt = cost_prompt(data)
    answer = await call_model([{"text": prompt}], COST_SYSTEM, 1500)
    parsed = parse_json_response(answer)
    if not isinstance(parsed, dict) or "summary" not in parsed:
        raise HTTPException(status_code=502, detail="The explanation could not be produced. Please try again.")
    dropped: list = []
    result = {
        "summary": (_clean_list([_text(parsed.get("summary"))], prompt, dropped) or [""])[0],
        "main_cost_drivers": _clean_list(_text_list(parsed.get("main_cost_drivers")), prompt, dropped)[:5],
        "ways_to_improve": _clean_list(_text_list(parsed.get("ways_to_improve")), prompt, dropped)[:6],
        "assumptions_to_check": _clean_list(_text_list(parsed.get("assumptions_to_check")), prompt, dropped)[:6],
        "warnings": _clean_list(_text_list(parsed.get("warnings")), prompt, dropped)[:5],
    }
    counter = [0]
    result = redact_in_object(result, counter)
    claims = [claim(text, "ai_generated", topic=topic) for topic in ("summary", "main_cost_drivers", "ways_to_improve", "assumptions_to_check", "warnings")
              for text in ([result[topic]] if topic == "summary" and result[topic] else result[topic] if topic != "summary" else [])]
    flags = ["unsupported_number_removed"] if dropped else []
    return CapabilityResult(
        payload={"success": True, "model": BEDROCK_MODEL_ID, "explanation": result},
        claims=claims, flags=flags, usage=getattr(answer, "usage", None), tools_used=["cost_calculator"],
        validation={"statements_removed": len(dropped)},
    )
