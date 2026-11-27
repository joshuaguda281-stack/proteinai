"""Geography, units, the protein catalogue and production profiles."""
import re
import unicodedata
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.api.deps import current_user, optional_user
from backend.core.db import get_db
from backend.domains.catalogue.models import PROTEIN_CATEGORIES, ProteinSource
from backend.domains.catalogue.service import slugify as _slugify
from backend.domains.geography.models import Country, Currency, Region, Unit
from backend.domains.identity.models import User
from backend.domains.identity.service import audit
from backend.domains.production.models import ProductionProfile

router = APIRouter(tags=["reference"])


# ---------- geography ----------

@router.get("/countries")
def countries(db: Session = Depends(get_db)):
    rows = db.scalars(select(Country).where(Country.is_enabled.is_(True)).order_by(Country.name)).all()
    return [{"code": c.code, "name": c.name, "default_currency": c.default_currency, "default_language": c.default_language} for c in rows]


@router.get("/regions")
def regions(
    country: str = Query(default="KE", min_length=2, max_length=2),
    parent: uuid.UUID | None = None,
    level: int | None = Query(default=None, ge=1, le=6),
    db: Session = Depends(get_db),
):
    query = select(Region).where(Region.country_code == country.upper())
    query = query.where(Region.parent_id == parent) if parent else query.where(Region.parent_id.is_(None))
    if level:
        query = query.where(Region.level == level)
    rows = db.scalars(query.order_by(Region.code)).all()
    return [{"id": str(r.id), "name": r.name, "code": r.code, "level": r.level, "parent_id": str(r.parent_id) if r.parent_id else None} for r in rows]


@router.get("/units")
def units(dimension: str | None = None, db: Session = Depends(get_db)):
    query = select(Unit).order_by(Unit.dimension, Unit.code)
    if dimension:
        query = query.where(Unit.dimension == dimension)
    return [{"code": u.code, "name": u.name, "dimension": u.dimension, "base_unit": u.base_unit, "to_base_factor": u.to_base_factor} for u in db.scalars(query)]


@router.get("/currencies")
def currencies(db: Session = Depends(get_db)):
    return [{"code": c.code, "name": c.name, "minor_unit_digits": c.minor_unit_digits} for c in db.scalars(select(Currency).order_by(Currency.code))]


# ---------- protein catalogue ----------
# The list is a starting point, not a complete database. Anything a user types is always accepted elsewhere in the app.

def _protein_out(p: ProteinSource) -> dict:
    return {
        "slug": p.slug, "category": p.category, "common_name": p.common_name, "scientific_name": p.scientific_name,
        "description": p.description, "is_user_defined": p.is_user_defined, "provenance": p.provenance, "status": p.status,
    }


class ProteinIn(BaseModel):
    common_name: str = Field(min_length=2, max_length=160)
    scientific_name: str | None = Field(default=None, max_length=200)
    category: str = "other"
    description: str | None = Field(default=None, max_length=2000)


@router.get("/proteins")
def list_proteins(
    q: str | None = Query(default=None, max_length=100),
    category: str | None = None,
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    visible = or_(ProteinSource.is_user_defined.is_(False), ProteinSource.status == "approved")
    if user:
        visible = or_(visible, ProteinSource.created_by == user.id)
    query = select(ProteinSource).where(visible)
    if category:
        query = query.where(ProteinSource.category == category)
    if q:
        like = f"%{q.strip().lower()}%"
        query = query.where(or_(func.lower(ProteinSource.common_name).like(like), func.lower(func.coalesce(ProteinSource.scientific_name, "")).like(like)))
    return [_protein_out(p) for p in db.scalars(query.order_by(ProteinSource.category, ProteinSource.common_name))]


@router.get("/proteins/{slug}")
def get_protein(slug: str, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    p = db.scalar(select(ProteinSource).where(ProteinSource.slug == slug))
    hidden = p is not None and p.is_user_defined and p.status != "approved" and (user is None or p.created_by != user.id)
    if p is None or hidden:
        raise HTTPException(status_code=404, detail="Protein not found.")
    return _protein_out(p)


@router.post("/proteins", status_code=201)
def propose_protein(body: ProteinIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Anyone signed in can propose a new protein. It stays a draft, visible only to them, until a reviewer approves it."""
    category = body.category if body.category in PROTEIN_CATEGORIES else "other"
    base = _slugify(body.common_name)
    slug = base
    while db.scalar(select(ProteinSource.id).where(ProteinSource.slug == slug)):
        slug = f"{base}-{uuid.uuid4().hex[:6]}"
    protein = ProteinSource(
        slug=slug, category=category, common_name=body.common_name.strip(),
        scientific_name=(body.scientific_name or "").strip() or None, description=body.description,
        is_user_defined=True, provenance="user_submitted", status="draft", created_by=user.id,
    )
    db.add(protein)
    audit(db, "protein.proposed", actor_id=user.id, entity_type="protein_source", entity_id=slug)
    db.commit()
    return _protein_out(protein)


# ---------- production profiles ----------

def _profile_out(p: ProductionProfile) -> dict:
    return {
        "slug": p.slug, "version": p.version, "name": p.name, "category": p.category, "status": p.status,
        "provenance": p.provenance, "definition": p.definition, "source_ids": p.source_ids,
        "review_note": None if p.status == "approved" else "Draft: structure only. Not reviewed. Do not treat as guidance.",
    }


@router.get("/production-profiles")
def list_profiles(db: Session = Depends(get_db)):
    latest = {}
    for p in db.scalars(select(ProductionProfile).order_by(ProductionProfile.slug, ProductionProfile.version)):
        latest[p.slug] = p
    return [_profile_out(p) for p in latest.values()]


@router.get("/production-profiles/{slug}")
def get_profile(slug: str, db: Session = Depends(get_db)):
    p = db.scalar(select(ProductionProfile).where(ProductionProfile.slug == slug).order_by(ProductionProfile.version.desc()))
    if p is None:
        raise HTTPException(status_code=404, detail="Production profile not found.")
    return _profile_out(p)
