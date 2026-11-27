import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.deps import require_roles
from backend.core.db import get_db
from backend.domains.geography.models import Region, Unit
from backend.domains.identity.models import Farm, FarmerProfile, User

router = APIRouter(tags=["farmers"])
farmer_only = require_roles("farmer", "admin")


class ProfileIn(BaseModel):
    farm_name: str | None = Field(default=None, max_length=160)
    bio: str | None = Field(default=None, max_length=2000)
    public_contact_ok: bool | None = None


class ProfileOut(BaseModel):
    farm_name: str | None
    bio: str | None
    public_contact_ok: bool
    verified_status: str


class FarmIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    region_id: uuid.UUID | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    area_value: float | None = Field(default=None, gt=0, le=10_000_000)
    area_unit: str | None = Field(default=None, max_length=20)
    water_source: str | None = Field(default=None, max_length=120)
    power_source: str | None = Field(default=None, max_length=120)
    connectivity: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)


class FarmPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    region_id: uuid.UUID | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    area_value: float | None = Field(default=None, gt=0, le=10_000_000)
    area_unit: str | None = Field(default=None, max_length=20)
    water_source: str | None = Field(default=None, max_length=120)
    power_source: str | None = Field(default=None, max_length=120)
    connectivity: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)


class FarmOut(BaseModel):
    id: str
    name: str
    region_id: str | None
    region_name: str | None
    latitude: float | None
    longitude: float | None
    area_value: float | None
    area_unit: str | None
    water_source: str | None
    power_source: str | None
    connectivity: str | None
    notes: str | None


def _profile(db: Session, user: User) -> FarmerProfile:
    profile = db.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user.id))
    if profile is None:  # admins and any farmer account created without one
        profile = FarmerProfile(user_id=user.id)
        db.add(profile)
        db.flush()
    return profile


def _check_refs(db: Session, region_id, area_unit, area_value):
    if region_id is not None and db.get(Region, region_id) is None:
        raise HTTPException(status_code=400, detail="That region does not exist.")
    if area_unit is not None:
        unit = db.get(Unit, area_unit)
        if unit is None or unit.dimension != "area":
            raise HTTPException(status_code=400, detail="Use an area unit such as acre, hectare or m2.")
    if (area_value is None) != (area_unit is None) and (area_value is not None or area_unit is not None):
        raise HTTPException(status_code=400, detail="Give both the area and its unit, or neither.")


def _farm_out(db: Session, farm: Farm) -> FarmOut:
    region = db.get(Region, farm.region_id) if farm.region_id else None
    return FarmOut(
        id=str(farm.id), name=farm.name, region_id=str(farm.region_id) if farm.region_id else None,
        region_name=region.name if region else None, latitude=farm.latitude, longitude=farm.longitude,
        area_value=farm.area_value, area_unit=farm.area_unit, water_source=farm.water_source,
        power_source=farm.power_source, connectivity=farm.connectivity, notes=farm.notes,
    )


def _own_farm(db: Session, user: User, farm_id: uuid.UUID) -> Farm:
    """Ownership check. Another user's farm looks exactly like a missing one."""
    farm = db.scalar(
        select(Farm).join(FarmerProfile, Farm.farmer_profile_id == FarmerProfile.id)
        .where(Farm.id == farm_id, FarmerProfile.user_id == user.id)
    )
    if farm is None:
        raise HTTPException(status_code=404, detail="Farm not found.")
    return farm


@router.get("/farmers/me", response_model=ProfileOut)
def get_profile(user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    p = _profile(db, user)
    db.commit()
    return ProfileOut(farm_name=p.farm_name, bio=p.bio, public_contact_ok=p.public_contact_ok, verified_status=p.verified_status)


@router.put("/farmers/me", response_model=ProfileOut)
def update_profile(body: ProfileIn, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    p = _profile(db, user)
    for field, value in body.model_dump(exclude_unset=True).items():
        if field == "public_contact_ok" and value is None:
            continue
        setattr(p, field, value)
    db.commit()
    return ProfileOut(farm_name=p.farm_name, bio=p.bio, public_contact_ok=p.public_contact_ok, verified_status=p.verified_status)


@router.get("/farms", response_model=list[FarmOut])
def list_farms(user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    p = _profile(db, user)
    farms = db.scalars(select(Farm).where(Farm.farmer_profile_id == p.id).order_by(Farm.created_at)).all()
    db.commit()
    return [_farm_out(db, f) for f in farms]


@router.post("/farms", status_code=201, response_model=FarmOut)
def create_farm(body: FarmIn, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    _check_refs(db, body.region_id, body.area_unit, body.area_value)
    p = _profile(db, user)
    farm = Farm(farmer_profile_id=p.id, **body.model_dump())
    db.add(farm)
    db.commit()
    return _farm_out(db, farm)


@router.get("/farms/{farm_id}", response_model=FarmOut)
def get_farm(farm_id: uuid.UUID, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    return _farm_out(db, _own_farm(db, user, farm_id))


@router.patch("/farms/{farm_id}", response_model=FarmOut)
def update_farm(farm_id: uuid.UUID, body: FarmPatch, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    farm = _own_farm(db, user, farm_id)
    changes = body.model_dump(exclude_unset=True)
    _check_refs(db, changes.get("region_id"), changes.get("area_unit", farm.area_unit), changes.get("area_value", farm.area_value))
    if "name" in changes and changes["name"] is None:
        changes.pop("name")
    for field, value in changes.items():
        setattr(farm, field, value)
    db.commit()
    return _farm_out(db, farm)


@router.delete("/farms/{farm_id}", status_code=204)
def delete_farm(farm_id: uuid.UUID, user: User = Depends(farmer_only), db: Session = Depends(get_db)):
    farm = _own_farm(db, user, farm_id)
    db.delete(farm)
    db.commit()
