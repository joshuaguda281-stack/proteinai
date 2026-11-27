"""Reference data: Kenya, counties, currency, units, the starter protein list, starter production profiles.

Idempotent: running it again adds only what is missing and never overwrites edits made by reviewers.

Trust notes (see architecture.md section 3):
- The protein list comes from the frontend suggestion list. It is a convenience list, not a database.
  Entries are marked provenance=ai_generated, status=draft until a reviewer approves them.
- Production profiles carry structure only. Every target number is null until a reviewer adds it from sources.
- Kenya's counties follow the First Schedule of the Constitution of Kenya, 2010. Names and codes 001 to 047
  were cross-checked on 2026-11-27 against a secondary source (Wikipedia, "Counties of Kenya").
  They have NOT yet been checked against the official text. Do that before relying on them.
"""
import json
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

import backend.models  # noqa: F401  (registers every table so foreign keys resolve)
from backend.domains.catalogue.models import ProteinSource
from backend.domains.geography.models import Country, Currency, Region, Unit
from backend.domains.production.models import ProductionProfile

logger = logging.getLogger("proteinai")
HERE = Path(__file__).resolve().parent

KENYA_COUNTIES = [
    "Mombasa", "Kwale", "Kilifi", "Tana River", "Lamu", "Taita-Taveta", "Garissa", "Wajir", "Mandera", "Marsabit",
    "Isiolo", "Meru", "Tharaka-Nithi", "Embu", "Kitui", "Machakos", "Makueni", "Nyandarua", "Nyeri", "Kirinyaga",
    "Murang'a", "Kiambu", "Turkana", "West Pokot", "Samburu", "Trans-Nzoia", "Uasin Gishu", "Elgeyo-Marakwet", "Nandi",
    "Baringo", "Laikipia", "Nakuru", "Narok", "Kajiado", "Kericho", "Bomet", "Kakamega", "Vihiga", "Bungoma", "Busia",
    "Siaya", "Kisumu", "Homa Bay", "Migori", "Kisii", "Nyamira", "Nairobi",
]  # position + 1 is the county code, 001 to 047

COUNTY_SOURCE_NOTE = (
    "Constitution of Kenya 2010, First Schedule. Cross-checked 2026-11-27 against a secondary source; "
    "not yet checked against the official text."
)

# code, name, dimension, base unit, factor to base. The acre factor is the exact international acre in square metres.
UNITS = [
    ("g", "gram", "mass", "kg", 0.001),
    ("kg", "kilogram", "mass", "kg", 1.0),
    ("tonne", "tonne", "mass", "kg", 1000.0),
    ("ml", "millilitre", "volume", "l", 0.001),
    ("l", "litre", "volume", "l", 1.0),
    ("m2", "square metre", "area", "m2", 1.0),
    ("acre", "acre", "area", "m2", 4046.8564224),
    ("hectare", "hectare", "area", "m2", 10000.0),
    ("count", "piece", "count", "count", 1.0),
    ("km", "kilometre", "length", "km", 1.0),
    ("day", "day", "time", "day", 1.0),
]

# Structure only. Stage names are generic and unreviewed. No target numbers.
PROFILE_STRUCTURE = {
    "insect": ("Insect production (starter)", ["egg", "larva", "pupa", "adult"]),
    "legume": ("Legume crop (starter)", ["germination", "vegetative growth", "flowering", "pod fill", "harvest"]),
    "plant_protein": ("Plant protein crop or product (starter)", ["planting", "growth", "harvest", "processing"]),
    "fungi": ("Mushroom or fungal production (starter)", ["inoculation", "colonisation", "fruiting", "harvest"]),
    "algae": ("Algae culture (starter)", ["inoculation", "growth", "harvest", "drying or processing"]),
    "emerging": ("Emerging protein source (starter)", ["set-up", "growth or culture", "harvest", "processing"]),
}


def _profile_definition(stages):
    return {
        "stages": [{"key": s.replace(" ", "_"), "name": s, "typical_days": None} for s in stages],
        "parameters": [
            {"key": "temperature_c", "unit": "C", "min": None, "max": None, "source_id": None},
            {"key": "humidity_pct", "unit": "%", "min": None, "max": None, "source_id": None},
            {"key": "co2_ppm", "unit": "ppm", "min": None, "max": None, "source_id": None},
        ],
        "inputs": [{"key": "primary_input", "unit": None}],
        "cost_templates": [{"key": k} for k in ("inputs", "labour", "energy", "water", "transport", "other")],
        "metrics": ["temperature_c", "humidity_pct", "co2_ppm"],
        "risks": [],
        "harvest": {},
        "storage": {},
        "review_note": "Structure only. A reviewer must add target ranges and timelines from cited sources.",
    }


def seed_reference_data(db: Session) -> dict:
    added = {"currencies": 0, "countries": 0, "units": 0, "regions": 0, "proteins": 0, "profiles": 0}

    if not db.get(Currency, "KES"):
        db.add(Currency(code="KES", name="Kenyan shilling", minor_unit_digits=2))
        added["currencies"] += 1
    db.flush()
    if not db.get(Country, "KE"):
        db.add(Country(code="KE", name="Kenya", default_currency="KES", default_language="en", is_enabled=True))
        added["countries"] += 1

    for code, name, dimension, base, factor in UNITS:
        if not db.get(Unit, code):
            db.add(Unit(code=code, name=name, dimension=dimension, base_unit=base, to_base_factor=factor))
            added["units"] += 1
    db.flush()

    existing = {r.code for r in db.scalars(select(Region).where(Region.country_code == "KE", Region.level == 1))}
    for index, name in enumerate(KENYA_COUNTIES, start=1):
        code = f"{index:03d}"
        if code not in existing:
            db.add(Region(country_code="KE", level=1, name=name, code=code, source_note=COUNTY_SOURCE_NOTE))
            added["regions"] += 1

    known = set(db.scalars(select(ProteinSource.slug)))
    for item in json.loads((HERE / "proteins.json").read_text()):
        if item["slug"] in known:
            continue
        db.add(
            ProteinSource(
                slug=item["slug"],
                category=item["category"],
                common_name=item["common_name"],
                scientific_name=item["scientific_name"],
                is_user_defined=False,
                provenance="ai_generated",
                status="draft",
            )
        )
        added["proteins"] += 1

    known_profiles = set(db.scalars(select(ProductionProfile.slug)))
    for category, (name, stages) in PROFILE_STRUCTURE.items():
        slug = f"{category}-starter"
        if slug in known_profiles:
            continue
        db.add(
            ProductionProfile(
                slug=slug, version=1, name=name, category=category, status="draft",
                provenance="ai_generated", definition=_profile_definition(stages), source_ids=[],
            )
        )
        added["profiles"] += 1

    db.commit()
    return added
