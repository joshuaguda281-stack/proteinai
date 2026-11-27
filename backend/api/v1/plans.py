"""Farm plans: divide land between enterprises, enter costs and expected yield and price, and see the results.

Areas come from a calculator. Costs, yields and prices are the farmer's own entries. The AI only suggests priorities
and explains the results.
"""
import uuid
from fractions import Fraction

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.ai import orchestrator
from backend.ai.capabilities.farmer import run_cost_explanation, run_plan
from backend.ai.tools.area_allocator import AllocationError, Enterprise, allocate_area, from_centi, to_centi
from backend.ai.tools.costing import Assumptions, CostLine, combine, round_minor, summarise
from backend.api.deps import require_roles
from backend.core.db import get_db
from backend.core.ratelimit import ai_rate_limit
from backend.core.validation import clean_text
from backend.domains.catalogue.models import ProteinSource
from backend.domains.catalogue.service import resolve_protein_name
from backend.domains.geography.models import Region, Unit
from backend.domains.identity.models import Farm, FarmerProfile, User
from backend.domains.identity.service import audit
from backend.domains.planning.models import FarmPlan, PlanAllocation

router = APIRouter(tags=["planning"])
farmer_only = require_roles("farmer", "admin")

MAX_PLANS = 30
MAX_ENTERPRISES = 8
YIELD_DIMENSIONS = ("mass", "count", "volume")


class EnterpriseIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    weight: float = Field(default=1.0, gt=0, le=100)
    min_area: float = Field(default=0.0, ge=0, le=10_000_000)
    ai_notes: dict | None = None  # the suggestions the browser received from the AI, kept with the plan


class AllocateIn(BaseModel):
    total_area_value: float = Field(gt=0, le=10_000_000)
    area_unit: str = Field(default="acre", max_length=20)
    reserve_percent: float = Field(default=10.0, ge=0, lt=60)
    enterprises: list[EnterpriseIn] = Field(min_length=1, max_length=MAX_ENTERPRISES)


class PlanIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    farm_id: uuid.UUID | None = None
    total_area_value: float | None = Field(default=None, gt=0, le=10_000_000)
    area_unit: str | None = Field(default=None, max_length=20)
    reserve_percent: float = Field(default=10.0, ge=0, lt=60)
    goals: str = Field(default="", max_length=1000)
    water: str = Field(default="", max_length=300)
    labour: str = Field(default="", max_length=300)
    budget: str = Field(default="", max_length=300)
    enterprises: list[EnterpriseIn] = Field(min_length=1, max_length=MAX_ENTERPRISES)


class AIPlanIn(BaseModel):
    farm_id: uuid.UUID | None = None
    total_area_value: float | None = Field(default=None, gt=0, le=10_000_000)
    area_unit: str | None = Field(default=None, max_length=20)
    reserve_percent: float = Field(default=10.0, ge=0, lt=60)
    goals: str = Field(default="", max_length=1000)
    water: str = Field(default="", max_length=300)
    labour: str = Field(default="", max_length=300)
    budget: str = Field(default="", max_length=300)
    enterprises: list[str] = Field(default_factory=list, max_length=6)


class CostLineIn(BaseModel):
    category: str = Field(min_length=1, max_length=60)
    description: str = Field(default="", max_length=200)
    amount: float = Field(ge=0, le=1_000_000_000)  # Kenyan shillings
    basis: str = Field(default="total", pattern="^(total|per_area)$")


class AssumptionsIn(BaseModel):
    cost_lines: list[CostLineIn] = Field(default_factory=list, max_length=30)
    yield_per_area: float | None = Field(default=None, ge=0, le=1_000_000_000)  # yield units per 1 area unit
    yield_unit: str | None = Field(default=None, max_length=20)
    price: float | None = Field(default=None, ge=0, le=1_000_000_000)  # shillings per yield unit


class CostExplainIn(BaseModel):
    plan_id: uuid.UUID


# ---------------- helpers ----------------

def _profile(db: Session, user: User) -> FarmerProfile:
    profile = db.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user.id))
    if profile is None:
        profile = FarmerProfile(user_id=user.id)
        db.add(profile)
        db.flush()
    return profile


def _own_plan(db: Session, user: User, plan_id: uuid.UUID) -> FarmPlan:
    plan = db.get(FarmPlan, plan_id)
    profile = db.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user.id))
    if plan is None or profile is None or plan.farmer_profile_id != profile.id:
        raise HTTPException(status_code=404, detail="Plan not found.")  # another farmer's plan looks like a missing one
    return plan


def _area_unit(db: Session, code: str) -> Unit:
    unit = db.get(Unit, code)
    if unit is None or unit.dimension != "area":
        raise HTTPException(status_code=400, detail="Use an area unit such as acre, hectare or m2.")
    return unit


def _resolve_area(db: Session, profile: FarmerProfile, farm_id, value, unit_code):
    """The total area and unit, from the request or from the chosen farm. Also the farm and its county name."""
    farm = None
    if farm_id:
        farm = db.get(Farm, farm_id)
        if farm is None or farm.farmer_profile_id != profile.id:
            raise HTTPException(status_code=400, detail="Choose one of your own farms.")
    if value is None and farm and farm.area_value:
        value, unit_code = farm.area_value, farm.area_unit
    if value is None:
        raise HTTPException(status_code=400, detail="Give the total area, or choose a farm that has its area filled in.")
    unit = _area_unit(db, unit_code or "acre")
    region = db.get(Region, farm.region_id) if farm and farm.region_id else None
    return value, unit.code, farm, region.name if region else None


def _allocate(total, reserve_percent, enterprises) -> dict:
    try:
        return allocate_area(total, reserve_percent, [Enterprise(e.name.strip(), e.weight, e.min_area) for e in enterprises])
    except AllocationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _clean_notes(notes: dict | None) -> dict:
    """Keep only short strings in the known lists, so a stored plan cannot carry arbitrary data."""
    out = {}
    for key in ("why", "considerations", "things_to_check", "risks", "category"):
        value = (notes or {}).get(key)
        if isinstance(value, str):
            out[key] = value[:600]
        elif isinstance(value, list):
            out[key] = [v[:400] for v in value if isinstance(v, str)][:6]
    return out


def _assumptions_from_json(data: dict) -> Assumptions:
    lines = [CostLine(l["category"], int(l["amount_minor"]), l.get("basis", "total"), l.get("description", "")) for l in data.get("cost_lines", [])]
    return Assumptions(lines, data.get("yield_per_area"), data.get("price_minor"))


def plan_detail(db: Session, plan: FarmPlan) -> dict:
    allocations = db.scalars(select(PlanAllocation).where(PlanAllocation.farm_plan_id == plan.id).order_by(PlanAllocation.position)).all()
    total_area = from_centi(plan.total_area_centi)
    rows, summaries = [], []
    for a in allocations:
        area = from_centi(a.area_centi)
        protein = db.get(ProteinSource, a.protein_source_id) if a.protein_source_id else None
        row = {
            "id": str(a.id), "kind": a.kind, "label": a.label, "protein_slug": protein.slug if protein else None,
            "area": area, "unit": plan.area_unit, "share_percent": round(a.area_centi / plan.total_area_centi * 100, 1),
            "weight": a.weight, "ai_notes": a.ai_notes or {}, "assumptions": a.assumptions or {}, "summary": None,
            "provenance": {"area": "computed", "assumptions": "user_submitted", "notes": "ai_generated"},
        }
        if a.kind == "enterprise":
            row["summary"] = summarise(area, _assumptions_from_json(a.assumptions or {}))
            summaries.append(row["summary"])
        rows.append(row)
    farm = db.get(Farm, plan.farm_id) if plan.farm_id else None
    return {
        "id": str(plan.id), "name": plan.name, "status": plan.status, "farm": {"id": str(farm.id), "name": farm.name} if farm else None,
        "total_area": total_area, "unit": plan.area_unit, "reserve_percent": plan.reserve_percent, "goals": plan.goals,
        "conditions": plan.conditions, "allocations": rows, "totals": combine(summaries), "created_at": plan.created_at.isoformat(),
        "currency": "KES",
    }


def _rows_for_explanation(detail: dict) -> list[dict]:
    return [{"label": r["label"], "area": r["area"], "unit": r["unit"], "summary": r["summary"]} for r in detail["allocations"] if r["kind"] == "enterprise"]


# ---------------- endpoints ----------------

@router.post("/farm-plans/allocate")
def allocate(body: AllocateIn, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    """Just the arithmetic: split an area by priority. Nothing is saved and no AI is used."""
    unit = _area_unit(db, body.area_unit)
    result = _allocate(body.total_area_value, body.reserve_percent, body.enterprises)
    return {
        "provenance": "computed", "unit": unit.code, "total": from_centi(result["total_centi"]), "reserve": from_centi(result["reserve_centi"]),
        "plots": [{"name": p["key"], "area": from_centi(p["area_centi"]), "share_percent": round(p["area_centi"] / result["total_centi"] * 100, 1)} for p in result["plots"]],
    }


@router.post("/ai/farmer/plan", dependencies=[Depends(ai_rate_limit)])
async def ai_plan(body: AIPlanIn, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    profile = _profile(db, user)
    total, unit, farm, county = _resolve_area(db, profile, body.farm_id, body.total_area_value, body.area_unit)
    names = [n.strip() for n in body.enterprises if n.strip()]
    result = await orchestrator.execute(
        "farmer.plan", user_id=user.id,
        handler=lambda: run_plan(
            total_centi=to_centi(total), unit=unit, county=county,
            goals=clean_text(body.goals, field="Goals", max_chars=1000), water=clean_text(body.water, field="Water", max_chars=300),
            labour=clean_text(body.labour, field="Labour", max_chars=300), budget=clean_text(body.budget, field="Budget", max_chars=300),
            reserve_percent=body.reserve_percent, names=names,
        ),
    )
    return JSONResponse(result)


@router.post("/farm-plans", status_code=201)
def save_plan(body: PlanIn, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    profile = _profile(db, user)
    if db.scalar(select(FarmPlan.id).where(FarmPlan.farmer_profile_id == profile.id).offset(MAX_PLANS)):
        raise HTTPException(status_code=400, detail=f"You can keep up to {MAX_PLANS} plans. Delete one first.")
    total, unit, farm, _ = _resolve_area(db, profile, body.farm_id, body.total_area_value, body.area_unit)
    result = _allocate(total, body.reserve_percent, body.enterprises)  # recomputed here: areas sent by a browser are never trusted
    plan = FarmPlan(
        farmer_profile_id=profile.id, farm_id=farm.id if farm else None, name=body.name.strip(), total_area_centi=result["total_centi"],
        area_unit=unit, reserve_percent=body.reserve_percent, goals=clean_text(body.goals, field="Goals", max_chars=1000) or None,
        conditions={k: clean_text(getattr(body, k), field=k.title(), max_chars=300) for k in ("water", "labour", "budget")}, status="draft",
    )
    db.add(plan)
    db.flush()
    plots = {p["key"]: p["area_centi"] for p in result["plots"]}
    for index, e in enumerate(body.enterprises):
        protein = resolve_protein_name(db, e.name, user.id)
        db.add(PlanAllocation(
            farm_plan_id=plan.id, kind="enterprise", protein_source_id=protein.id, label=e.name.strip(), position=index,
            area_centi=plots[e.name.strip()], weight=e.weight, ai_notes=_clean_notes(e.ai_notes), assumptions={}, provenance="computed",
        ))
    db.add(PlanAllocation(farm_plan_id=plan.id, kind="reserve", label="Reserve: paths, water, buildings, buffers", position=len(body.enterprises),
                          area_centi=result["reserve_centi"], weight=0, provenance="computed"))
    audit(db, "plan.created", actor_id=user.id, entity_type="farm_plan", entity_id=plan.id)
    db.commit()
    return plan_detail(db, plan)


@router.get("/farm-plans")
def my_plans(user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    profile = db.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user.id))
    if profile is None:
        return []
    plans = db.scalars(select(FarmPlan).where(FarmPlan.farmer_profile_id == profile.id).order_by(FarmPlan.created_at.desc())).all()
    out = []
    for p in plans:
        count = len(db.scalars(select(PlanAllocation.id).where(PlanAllocation.farm_plan_id == p.id, PlanAllocation.kind == "enterprise")).all())
        out.append({"id": str(p.id), "name": p.name, "total_area": from_centi(p.total_area_centi), "unit": p.area_unit, "enterprises": count, "created_at": p.created_at.isoformat()})
    return out


@router.get("/farm-plans/{plan_id}")
def get_plan(plan_id: uuid.UUID, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    return plan_detail(db, _own_plan(db, user, plan_id))


@router.put("/farm-plans/{plan_id}/allocations/{allocation_id}/assumptions")
def set_assumptions(plan_id: uuid.UUID, allocation_id: uuid.UUID, body: AssumptionsIn, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    plan = _own_plan(db, user, plan_id)
    allocation = db.get(PlanAllocation, allocation_id)
    if allocation is None or allocation.farm_plan_id != plan.id or allocation.kind != "enterprise":
        raise HTTPException(status_code=404, detail="Enterprise not found in this plan.")
    if body.yield_per_area is not None and body.yield_unit is None:
        raise HTTPException(status_code=400, detail="Say what the yield is measured in, for example kg.")
    if body.yield_unit is not None:
        unit = db.get(Unit, body.yield_unit)
        if unit is None or unit.dimension not in YIELD_DIMENSIONS:
            raise HTTPException(status_code=400, detail="The yield unit must be a weight, volume or count, such as kg.")
    allocation.assumptions = {
        "cost_lines": [
            {"category": l.category.strip(), "description": l.description.strip(), "basis": l.basis, "amount_minor": round_minor(Fraction(str(l.amount)) * 100)}
            for l in body.cost_lines
        ],
        "yield_per_area": body.yield_per_area, "yield_unit": body.yield_unit,
        "price_minor": round_minor(Fraction(str(body.price)) * 100) if body.price is not None else None,
    }
    audit(db, "plan.assumptions_set", actor_id=user.id, entity_type="plan_allocation", entity_id=allocation.id)
    db.commit()
    return plan_detail(db, plan)


@router.delete("/farm-plans/{plan_id}", status_code=204)
def delete_plan(plan_id: uuid.UUID, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    plan = _own_plan(db, user, plan_id)
    db.delete(plan)
    audit(db, "plan.deleted", actor_id=user.id, entity_type="farm_plan", entity_id=plan_id)
    db.commit()


@router.post("/ai/farmer/cost", dependencies=[Depends(ai_rate_limit)])
async def ai_cost(body: CostExplainIn, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    plan = _own_plan(db, user, body.plan_id)
    detail = plan_detail(db, plan)
    rows = _rows_for_explanation(detail)
    if not any(r["summary"]["total_cost_minor"] for r in rows):
        raise HTTPException(status_code=400, detail="Enter some costs first, then ask for an explanation.")
    result = await orchestrator.execute("farmer.cost", user_id=user.id, handler=lambda: run_cost_explanation(plan.name, rows, detail["totals"]))
    return JSONResponse(result)
