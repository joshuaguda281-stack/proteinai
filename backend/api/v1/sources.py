"""The reference-source registry. Reviewers and admins add and approve sources. Everyone can read approved ones."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.deps import optional_user, require_roles
from backend.core.db import get_db
from backend.domains.identity.models import User
from backend.domains.identity.service import audit
from backend.domains.knowledge.models import PUBLISHER_TYPES, SOURCE_STATUSES, TRUST_TIERS, Source

router = APIRouter(prefix="/sources", tags=["knowledge"])
reviewer = require_roles("reviewer", "admin")


class SourceIn(BaseModel):
    publisher: str = Field(min_length=1, max_length=200)
    publisher_type: str = "other"
    title: str = Field(min_length=1, max_length=400)
    authors: str | None = Field(default=None, max_length=400)
    identifier: str | None = Field(default=None, max_length=200)
    url: str | None = Field(default=None, max_length=500)
    published_on: date | None = None
    retrieved_on: date | None = None
    licence_note: str | None = Field(default=None, max_length=2000)
    trust_tier: str = "unrated"
    language: str = Field(default="en", max_length=8)


class SourcePatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=400)
    publisher: str | None = Field(default=None, min_length=1, max_length=200)
    publisher_type: str | None = None
    authors: str | None = Field(default=None, max_length=400)
    identifier: str | None = Field(default=None, max_length=200)
    url: str | None = Field(default=None, max_length=500)
    published_on: date | None = None
    retrieved_on: date | None = None
    licence_note: str | None = Field(default=None, max_length=2000)
    trust_tier: str | None = None
    status: str | None = None


def _out(s: Source) -> dict:
    return {
        "id": str(s.id), "publisher": s.publisher, "publisher_type": s.publisher_type, "title": s.title, "authors": s.authors,
        "identifier": s.identifier, "url": s.url, "published_on": s.published_on.isoformat() if s.published_on else None,
        "retrieved_on": s.retrieved_on.isoformat() if s.retrieved_on else None, "licence_note": s.licence_note,
        "trust_tier": s.trust_tier, "language": s.language, "status": s.status,
    }


def _validate(publisher_type=None, trust_tier=None, status=None):
    for value, allowed, label in ((publisher_type, PUBLISHER_TYPES, "publisher_type"), (trust_tier, TRUST_TIERS, "trust_tier"), (status, SOURCE_STATUSES, "status")):
        if value is not None and value not in allowed:
            raise HTTPException(status_code=400, detail=f"{label} must be one of: {', '.join(allowed)}.")


@router.get("")
def list_sources(status: str | None = None, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    is_reviewer = user is not None and user.role in ("reviewer", "admin")
    query = select(Source).order_by(Source.publisher, Source.title)
    if is_reviewer and status:
        _validate(status=status)
        query = query.where(Source.status == status)
    elif not is_reviewer:
        query = query.where(Source.status == "approved")
    return [_out(s) for s in db.scalars(query)]


@router.get("/{source_id}")
def get_source(source_id: uuid.UUID, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    s = db.get(Source, source_id)
    if s is None or (s.status != "approved" and not (user and user.role in ("reviewer", "admin"))):
        raise HTTPException(status_code=404, detail="Source not found.")
    return _out(s)


@router.post("", status_code=201)
def create_source(body: SourceIn, user: User = Depends(reviewer), db: Session = Depends(get_db)):
    _validate(body.publisher_type, body.trust_tier)
    s = Source(**body.model_dump(), status="draft", created_by=user.id)
    db.add(s)
    db.flush()
    audit(db, "source.created", actor_id=user.id, entity_type="source", entity_id=s.id)
    db.commit()
    return _out(s)


@router.patch("/{source_id}")
def update_source(source_id: uuid.UUID, body: SourcePatch, user: User = Depends(reviewer), db: Session = Depends(get_db)):
    s = db.get(Source, source_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Source not found.")
    changes = body.model_dump(exclude_unset=True)
    _validate(changes.get("publisher_type"), changes.get("trust_tier"), changes.get("status"))
    if changes.get("status") == "approved":
        # Four-eyes rule: a reviewer cannot approve what they created. Admins may.
        if s.created_by == user.id and user.role != "admin":
            raise HTTPException(status_code=403, detail="Another reviewer must approve a source you created.")
        s.reviewed_by = user.id
    for field, value in changes.items():
        if value is None and field in ("title", "publisher", "status", "trust_tier", "publisher_type"):
            continue
        setattr(s, field, value)
    audit(db, "source.updated", actor_id=user.id, entity_type="source", entity_id=s.id, detail={"fields": sorted(changes)})
    db.commit()
    return _out(s)
