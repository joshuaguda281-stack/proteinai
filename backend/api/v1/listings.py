"""Listings: a farmer advertises a product. Consumers browse them and see where each one comes from."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.api.deps import optional_user, require_roles
from backend.core.db import get_db
from backend.domains.catalogue.models import ProteinSource
from backend.domains.catalogue.service import protein_out, resolve_protein_name
from backend.domains.geography.models import Currency, Region, Unit
from backend.domains.identity.models import Farm, FarmerProfile, User
from backend.domains.identity.service import audit
from backend.domains.marketplace.models import LISTING_STATUSES, Listing

router = APIRouter(tags=["marketplace"])
farmer_only = require_roles("farmer", "admin")

MAX_ACTIVE_PER_FARMER = 50
QUANTITY_DIMENSIONS = ("mass", "count", "volume")


class ListingIn(BaseModel):
    protein_name: str = Field(min_length=2, max_length=160)
    farm_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=2000)
    quantity_value: float | None = Field(default=None, gt=0, le=1_000_000_000)
    quantity_unit: str | None = Field(default=None, max_length=20)
    price_value: float | None = Field(default=None, ge=0, le=1_000_000_000)  # in major units, for example shillings
    price_unit: str | None = Field(default=None, max_length=20)  # the unit the price is for, for example kg
    harvested_on: date | None = None


class ListingPatch(BaseModel):
    description: str | None = Field(default=None, max_length=2000)
    quantity_value: float | None = Field(default=None, gt=0, le=1_000_000_000)
    quantity_unit: str | None = Field(default=None, max_length=20)
    price_value: float | None = Field(default=None, ge=0, le=1_000_000_000)
    price_unit: str | None = Field(default=None, max_length=20)
    harvested_on: date | None = None
    status: str | None = None


def _check_unit(db: Session, code: str | None, label: str):
    if code is None:
        return
    unit = db.get(Unit, code)
    if unit is None or unit.dimension not in QUANTITY_DIMENSIONS:
        raise HTTPException(status_code=400, detail=f"{label} must be a unit of weight, volume or count, such as kg.")


def _check_pairs(quantity_value, quantity_unit, price_value, price_unit):
    if (quantity_value is None) != (quantity_unit is None):
        raise HTTPException(status_code=400, detail="Give both the quantity and its unit, or neither.")
    if price_value is not None and price_unit is None:
        raise HTTPException(status_code=400, detail="Say what the price is for, for example per kg.")


def _minor(db: Session, value: float | None, currency: str = "KES") -> int | None:
    if value is None:
        return None
    digits = db.get(Currency, currency).minor_unit_digits
    return round(value * 10**digits)


def _lot_code(db: Session, region: Region | None, when: date) -> str:
    base = f"KE-{region.code if region else 'XXX'}-{when:%Y%m%d}"
    while True:
        code = f"{base}-{uuid.uuid4().hex[:4].upper()}"
        if not db.scalar(select(Listing.id).where(Listing.lot_code == code)):
            return code


def listing_out(db: Session, listing: Listing, viewer: User | None = None, detail: bool = False) -> dict:
    profile = db.get(FarmerProfile, listing.farmer_profile_id)
    owner = db.get(User, profile.user_id)
    farm = db.get(Farm, listing.farm_id) if listing.farm_id else None
    region = db.get(Region, listing.region_id) if listing.region_id else None
    protein = db.get(ProteinSource, listing.protein_source_id)
    currency = db.get(Currency, listing.currency)
    price = None
    if listing.price_minor is not None:
        price = {
            "amount": listing.price_minor / 10**currency.minor_unit_digits, "currency": listing.currency, "per": listing.price_unit,
            "provenance": "user_submitted", "label": "Price set by the farmer",
        }
    out = {
        "id": str(listing.id), "title": listing.title, "description": listing.description, "status": listing.status,
        "quantity": {"value": listing.quantity_value, "unit": listing.quantity_unit} if listing.quantity_value is not None else None,
        "price": price, "protein": protein_out(protein),
        "origin": {
            "farmer_name": owner.display_name, "farm_name": farm.name if farm else profile.farm_name,
            "county": region.name if region else None, "county_code": region.code if region else None,
            "lot_code": listing.lot_code, "harvested_on": listing.harvested_on.isoformat() if listing.harvested_on else None,
            "listed_on": listing.created_at.date().isoformat(), "farmer_verified_status": profile.verified_status,
        },
        "is_mine": viewer is not None and owner.id == viewer.id,
    }
    if detail and viewer is not None and owner.id != viewer.id and profile.public_contact_ok:
        out["contact"] = {"email": owner.email}  # shown only if the farmer chose to share it, and only to signed-in users
    return out


@router.get("/listings")
def browse(
    q: str | None = Query(default=None, max_length=100),
    category: str | None = None,
    protein: str | None = Query(default=None, max_length=120),
    region: uuid.UUID | None = None,
    limit: int = Query(default=24, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    viewer: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    query = select(Listing).join(ProteinSource, Listing.protein_source_id == ProteinSource.id).where(Listing.status == "active")
    if category:
        query = query.where(ProteinSource.category == category)
    if protein:
        query = query.where(ProteinSource.slug == protein)
    if region:
        query = query.where(Listing.region_id == region)
    if q:
        like = f"%{q.strip().lower()}%"
        query = query.where(or_(func.lower(Listing.title).like(like), func.lower(ProteinSource.common_name).like(like),
                                func.lower(func.coalesce(ProteinSource.scientific_name, "")).like(like)))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(Listing.created_at.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": [listing_out(db, l, viewer) for l in rows]}


@router.get("/listings/mine")
def my_listings(user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    profile = db.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user.id))
    if profile is None:
        return []
    rows = db.scalars(select(Listing).where(Listing.farmer_profile_id == profile.id).order_by(Listing.created_at.desc())).all()
    return [listing_out(db, l, user) for l in rows]


@router.get("/listings/{listing_id}")
def get_listing(listing_id: uuid.UUID, viewer: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    listing = db.get(Listing, listing_id)
    out = listing_out(db, listing, viewer, detail=True) if listing else None
    if out is None or (listing.status == "withdrawn" and not out["is_mine"]):
        raise HTTPException(status_code=404, detail="Listing not found.")
    return out


@router.post("/listings", status_code=201)
def create_listing(body: ListingIn, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    profile = db.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user.id))
    if profile is None:
        profile = FarmerProfile(user_id=user.id)
        db.add(profile)
        db.flush()
    _check_pairs(body.quantity_value, body.quantity_unit, body.price_value, body.price_unit)
    _check_unit(db, body.quantity_unit, "The quantity unit")
    _check_unit(db, body.price_unit, "The price unit")
    if body.harvested_on and body.harvested_on > date.today():
        raise HTTPException(status_code=400, detail="The harvest date cannot be in the future.")
    active = db.scalar(select(func.count()).select_from(Listing).where(Listing.farmer_profile_id == profile.id, Listing.status == "active"))
    if active >= MAX_ACTIVE_PER_FARMER:
        raise HTTPException(status_code=400, detail=f"You can have up to {MAX_ACTIVE_PER_FARMER} active listings.")

    farm = None
    if body.farm_id:
        farm = db.get(Farm, body.farm_id)
        if farm is None or farm.farmer_profile_id != profile.id:
            raise HTTPException(status_code=400, detail="Choose one of your own farms.")
    region = db.get(Region, farm.region_id) if farm and farm.region_id else None

    protein = resolve_protein_name(db, body.protein_name, user.id)
    listing = Listing(
        farmer_profile_id=profile.id, farm_id=farm.id if farm else None, protein_source_id=protein.id, title=protein.common_name,
        description=body.description, quantity_value=body.quantity_value, quantity_unit=body.quantity_unit,
        price_minor=_minor(db, body.price_value), currency="KES", price_unit=body.price_unit,
        region_id=region.id if region else None, harvested_on=body.harvested_on,
        lot_code=_lot_code(db, region, body.harvested_on or date.today()), status="active", provenance="user_submitted",
    )
    db.add(listing)
    db.flush()
    audit(db, "listing.created", actor_id=user.id, entity_type="listing", entity_id=listing.id)
    db.commit()
    return listing_out(db, listing, user, detail=True)


@router.patch("/listings/{listing_id}")
def update_listing(listing_id: uuid.UUID, body: ListingPatch, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    listing = db.get(Listing, listing_id)
    profile = db.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user.id))
    if listing is None or profile is None or listing.farmer_profile_id != profile.id:
        raise HTTPException(status_code=404, detail="Listing not found.")  # another farmer's listing looks like a missing one
    changes = body.model_dump(exclude_unset=True)
    if "status" in changes and changes["status"] not in LISTING_STATUSES:
        raise HTTPException(status_code=400, detail=f"Status must be one of: {', '.join(LISTING_STATUSES)}.")
    qv = changes.get("quantity_value", listing.quantity_value)
    qu = changes.get("quantity_unit", listing.quantity_unit)
    pv = changes["price_value"] if "price_value" in changes else (listing.price_minor / 100 if listing.price_minor is not None else None)
    pu = changes.get("price_unit", listing.price_unit)
    _check_pairs(qv, qu, pv, pu)
    _check_unit(db, qu, "The quantity unit")
    _check_unit(db, pu, "The price unit")
    if changes.get("harvested_on") and changes["harvested_on"] > date.today():
        raise HTTPException(status_code=400, detail="The harvest date cannot be in the future.")
    if "price_value" in changes:
        listing.price_minor = _minor(db, changes.pop("price_value"))
    for field, value in changes.items():
        setattr(listing, field, value)
    audit(db, "listing.updated", actor_id=user.id, entity_type="listing", entity_id=listing.id, detail={"fields": sorted(body.model_dump(exclude_unset=True))})
    db.commit()
    return listing_out(db, listing, user, detail=True)
