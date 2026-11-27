"""Catalogue rules: finding or creating protein sources, and choosing the best nutrition record."""
import re
import unicodedata
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.catalogue.models import NutritionRecord, ProteinSource
from backend.domains.knowledge.models import Source

ESTIMATE_LABEL = "AI estimate, not a measured value. It does not come from a laboratory or a food-composition table."


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:100] or "protein"


def unique_slug(db: Session, base: str) -> str:
    slug = base
    while db.scalar(select(ProteinSource.id).where(ProteinSource.slug == slug)):
        slug = f"{base}-{uuid.uuid4().hex[:6]}"
    return slug


def resolve_protein_name(db: Session, raw: str, created_by) -> ProteinSource:
    """Match what a person typed ("Mealworms" or "Mealworms (Tenebrio molitor)") to a catalogue entry.

    An unfamiliar name is never rejected: it becomes a draft entry marked as user-submitted.
    """
    name = " ".join(raw.split())
    match = re.match(r"^(.*?)\s*\(([^()]+)\)\s*$", name)
    common = (match.group(1) if match else name).strip()
    scientific = match.group(2).strip() if match else None

    # Match on the slug first: it ignores case, accents and punctuation. SQLite's lower() only handles plain ASCII,
    # so comparing lower-cased names would treat "Ṣẹ̀kẹ̀ṣẹ̀kẹ̀" and "ṣẹ̀kẹ̀ṣẹ̀kẹ̀" as two different proteins.
    same_slug = db.scalar(select(ProteinSource).where(ProteinSource.slug == slugify(common)))
    if same_slug:
        return same_slug

    candidates = [(func.lower(ProteinSource.common_name), common.lower())]
    if scientific:
        candidates.append((func.lower(ProteinSource.scientific_name), scientific.lower()))
    candidates.append((func.lower(ProteinSource.scientific_name), common.lower()))
    for column, value in candidates:
        found = db.scalar(select(ProteinSource).where(column == value).order_by(ProteinSource.is_user_defined, ProteinSource.created_at))
        if found:
            return found

    protein = ProteinSource(
        slug=unique_slug(db, slugify(common)), category="other", common_name=common[:160],
        scientific_name=scientific[:200] if scientific else None, is_user_defined=True,
        provenance="user_submitted", status="draft", created_by=created_by,
    )
    db.add(protein)
    db.flush()
    return protein


def protein_out(p: ProteinSource) -> dict:
    return {"slug": p.slug, "category": p.category, "common_name": p.common_name, "scientific_name": p.scientific_name,
            "is_user_defined": p.is_user_defined, "provenance": p.provenance, "status": p.status}


def best_nutrition(db: Session, protein_id) -> NutritionRecord | None:
    """An approved, verified record wins. Otherwise the newest AI estimate.

    A reviewer-entered value that has not been approved yet is never shown, and is never shown as an AI estimate.
    """
    records = list(db.scalars(select(NutritionRecord).where(NutritionRecord.protein_source_id == protein_id).order_by(NutritionRecord.created_at.desc())))
    for record in records:
        if record.provenance == "verified" and record.status == "approved":
            return record
    for record in records:
        if record.provenance == "ai_generated":
            return record
    return None


def _range(low, high):
    return None if low is None and high is None else {"low": low, "high": high}


def nutrition_out(db: Session, record: NutritionRecord) -> dict:
    source = db.get(Source, record.source_id) if record.source_id else None
    verified = record.provenance == "verified" and record.status == "approved" and source is not None
    details = record.details or {}
    return {
        "id": str(record.id),
        "per_quantity_g": record.per_quantity_g,
        "basis": record.basis,
        "protein_percent": _range(record.protein_g_low, record.protein_g_high),
        "energy_kcal": _range(record.energy_kcal_low, record.energy_kcal_high),
        "fat_percent": _range(record.fat_g_low, record.fat_g_high),
        "carbohydrate_percent": _range(record.carbohydrate_g_low, record.carbohydrate_g_high),
        "fibre_percent": _range(record.fibre_g_low, record.fibre_g_high),
        "key_nutrients": details.get("key_nutrients", []),
        "amino_acid_notes": details.get("amino_acid_notes", ""),
        "nutritional_benefits": details.get("nutritional_benefits", []),
        "cautions": details.get("cautions", []),
        "estimate_note": details.get("estimate_note", ""),
        "confidence": record.confidence,
        "provenance": "verified" if verified else "ai_generated",
        "status": record.status,
        "label": f"From {source.publisher}: {source.title}" if verified else ESTIMATE_LABEL,
        "source": {"id": str(source.id), "publisher": source.publisher, "title": source.title, "url": source.url} if verified else None,
    }
