"""Farms and ownership, reference data, the protein catalogue, production profiles, and the source registry."""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend.core import db as database
from backend.core.security import hash_password
from backend.domains.catalogue.models import ProteinSource
from backend.domains.geography.models import Region
from backend.domains.identity.models import User
from backend.seeds.reference import KENYA_COUNTIES, seed_reference_data

PW = "correct horse battery"


def new_client(app):
    return TestClient(app)


def signed_in(app, email, role="farmer"):
    c = new_client(app)
    r = c.post("/api/v1/auth/register", json={"email": email, "password": PW, "display_name": email.split("@")[0], "role": role})
    assert r.status_code == 201, r.text
    c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return c


def staff(app, email, role):
    """A reviewer or admin. They can only be created outside the public API."""
    uid = uuid.uuid4()
    with database.SessionLocal() as s:
        s.add(User(id=uid, auth_provider="local", auth_subject=str(uid), email=email, password_hash=hash_password(PW),
                   display_name=role, role=role, country_code="KE"))
        s.commit()
    c = new_client(app)
    r = c.post("/api/v1/auth/login", json={"email": email, "password": PW})
    c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return c


@pytest.fixture
def app(app_client):
    return app_client.app


def kisumu_id(client):
    regions = client.get("/api/v1/regions?country=KE").json()
    return next(r["id"] for r in regions if r["name"] == "Kisumu")


# ================= farms and ownership =================

def test_farmer_creates_and_lists_a_20_acre_farm(app):
    amina = signed_in(app, "amina@example.com")
    r = amina.post("/api/v1/farms", json={"name": "Kisumu plot", "region_id": kisumu_id(amina), "area_value": 20, "area_unit": "acre",
                                          "water_source": "borehole", "latitude": -0.09, "longitude": 34.76})
    assert r.status_code == 201
    farm = r.json()
    assert farm["area_value"] == 20 and farm["area_unit"] == "acre" and farm["region_name"] == "Kisumu"
    assert [f["id"] for f in amina.get("/api/v1/farms").json()] == [farm["id"]]


def test_another_users_farm_is_invisible_and_untouchable(app):
    amina = signed_in(app, "amina@example.com")
    juma = signed_in(app, "juma@example.com")
    farm_id = amina.post("/api/v1/farms", json={"name": "Amina's farm"}).json()["id"]
    # Another farmer sees 404, exactly as if the farm did not exist.
    assert juma.get(f"/api/v1/farms/{farm_id}").status_code == 404
    assert juma.patch(f"/api/v1/farms/{farm_id}", json={"name": "stolen"}).status_code == 404
    assert juma.delete(f"/api/v1/farms/{farm_id}").status_code == 404
    assert juma.get("/api/v1/farms").json() == []
    assert amina.get(f"/api/v1/farms/{farm_id}").json()["name"] == "Amina's farm"  # untouched


def test_consumers_and_anonymous_users_cannot_use_farm_endpoints(app):
    sam = signed_in(app, "sam@example.com", role="consumer")
    assert sam.get("/api/v1/farms").status_code == 403
    assert sam.post("/api/v1/farms", json={"name": "x"}).status_code == 403
    assert sam.get("/api/v1/farmers/me").status_code == 403
    anon = new_client(app)
    assert anon.get("/api/v1/farms").status_code == 401


def test_farm_validation(app):
    amina = signed_in(app, "amina@example.com")
    bad = [
        {"name": "x", "area_value": 5, "area_unit": "kg"},  # not an area unit
        {"name": "x", "area_value": 5},  # value without unit
        {"name": "x", "area_unit": "acre"},  # unit without value
        {"name": "x", "region_id": str(uuid.uuid4())},  # unknown region
    ]
    for body in bad:
        assert amina.post("/api/v1/farms", json=body).status_code == 400, body
    assert amina.post("/api/v1/farms", json={"name": "x", "area_value": -1, "area_unit": "acre"}).status_code == 422
    assert amina.post("/api/v1/farms", json={"name": "x", "latitude": 120}).status_code == 422
    assert amina.post("/api/v1/farms", json={"name": ""}).status_code == 422


def test_patch_and_delete_own_farm(app):
    amina = signed_in(app, "amina@example.com")
    fid = amina.post("/api/v1/farms", json={"name": "A", "area_value": 2, "area_unit": "hectare"}).json()["id"]
    r = amina.patch(f"/api/v1/farms/{fid}", json={"notes": "red soil", "area_value": 3})
    assert r.status_code == 200 and r.json()["notes"] == "red soil" and r.json()["area_value"] == 3 and r.json()["area_unit"] == "hectare"
    assert amina.delete(f"/api/v1/farms/{fid}").status_code == 204
    assert amina.get(f"/api/v1/farms/{fid}").status_code == 404


def test_farmer_profile_defaults_keep_contact_private(app):
    amina = signed_in(app, "amina@example.com")
    p = amina.get("/api/v1/farmers/me").json()
    assert p["public_contact_ok"] is False and p["verified_status"] == "unverified"
    r = amina.put("/api/v1/farmers/me", json={"farm_name": "Amina Farms", "bio": "Mealworms"})
    assert r.json()["farm_name"] == "Amina Farms"
    # A farmer cannot verify themselves through this endpoint.
    amina.put("/api/v1/farmers/me", json={"verified_status": "verified"})
    assert amina.get("/api/v1/farmers/me").json()["verified_status"] == "unverified"


# ================= reference data =================

def test_kenya_and_its_47_counties(app):
    anon = new_client(app)
    assert [c["code"] for c in anon.get("/api/v1/countries").json()] == ["KE"]
    regions = anon.get("/api/v1/regions?country=KE").json()
    assert len(regions) == 47 == len(KENYA_COUNTIES)
    by_code = {r["code"]: r["name"] for r in regions}
    assert by_code["001"] == "Mombasa" and by_code["042"] == "Kisumu" and by_code["047"] == "Nairobi"
    assert anon.get("/api/v1/regions?country=UG").json() == []  # other countries are just missing rows, not errors


def test_units_include_exact_acre_and_hectare(app):
    units = {u["code"]: u for u in new_client(app).get("/api/v1/units?dimension=area").json()}
    assert units["acre"]["to_base_factor"] == pytest.approx(4046.8564224)
    assert units["hectare"]["to_base_factor"] == 10000
    assert 20 * units["acre"]["to_base_factor"] / units["hectare"]["to_base_factor"] == pytest.approx(8.0937, rel=1e-4)


def test_seeding_is_idempotent_and_keeps_reviewer_edits(app):
    with database.SessionLocal() as s:
        mealworm = s.scalar(select(ProteinSource).where(ProteinSource.slug == "mealworms"))
        mealworm.status, mealworm.provenance = "approved", "verified"
        s.commit()
        again = seed_reference_data(s)
        assert set(again.values()) == {0}
        assert s.scalar(select(func.count()).select_from(Region)) == 47
        assert s.scalar(select(ProteinSource).where(ProteinSource.slug == "mealworms")).status == "approved"


def test_seeded_protein_list_is_marked_unreviewed(app):
    proteins = new_client(app).get("/api/v1/proteins").json()
    assert len(proteins) == 54
    assert {p["category"] for p in proteins} == {"insect", "legume", "plant_protein", "fungi", "algae", "emerging"}
    assert all(p["status"] == "draft" and p["provenance"] == "ai_generated" for p in proteins)


def test_protein_search_by_common_and_scientific_name(app):
    anon = new_client(app)
    assert any(p["slug"] == "mealworms" for p in anon.get("/api/v1/proteins?q=mealw").json())
    assert any(p["slug"] == "mealworms" for p in anon.get("/api/v1/proteins?q=tenebrio").json())
    assert all(p["category"] == "fungi" for p in anon.get("/api/v1/proteins?category=fungi").json())
    assert anon.get("/api/v1/proteins/does-not-exist").status_code == 404


def test_a_user_can_propose_any_protein_and_it_stays_private_until_reviewed(app):
    amina = signed_in(app, "amina@example.com")
    juma = signed_in(app, "juma@example.com")
    r = amina.post("/api/v1/proteins", json={"common_name": "Ṣẹ̀kẹ̀ṣẹ̀kẹ̀ bean paste", "category": "legume"})
    assert r.status_code == 201
    slug = r.json()["slug"]
    assert r.json()["status"] == "draft" and r.json()["provenance"] == "user_submitted" and r.json()["is_user_defined"] is True
    assert amina.get(f"/api/v1/proteins/{slug}").status_code == 200
    assert juma.get(f"/api/v1/proteins/{slug}").status_code == 404
    assert new_client(app).get(f"/api/v1/proteins/{slug}").status_code == 404
    assert all(p["slug"] != slug for p in juma.get("/api/v1/proteins").json())
    # A duplicate name gets its own slug instead of failing. An unknown category falls back to "other".
    r2 = amina.post("/api/v1/proteins", json={"common_name": "Ṣẹ̀kẹ̀ṣẹ̀kẹ̀ bean paste", "category": "made-up"})
    assert r2.status_code == 201 and r2.json()["slug"] != slug and r2.json()["category"] == "other"
    assert new_client(app).post("/api/v1/proteins", json={"common_name": "Anything"}).status_code == 401


def test_starter_production_profiles_contain_no_unreviewed_numbers(app):
    profiles = new_client(app).get("/api/v1/production-profiles").json()
    assert {p["category"] for p in profiles} == {"insect", "legume", "plant_protein", "fungi", "algae", "emerging"}
    for p in profiles:
        assert p["status"] == "draft" and p["provenance"] == "ai_generated" and "Not reviewed" in p["review_note"]
        for param in p["definition"]["parameters"]:
            assert param["min"] is None and param["max"] is None and param["source_id"] is None
        assert all(stage["typical_days"] is None for stage in p["definition"]["stages"])
    assert new_client(app).get("/api/v1/production-profiles/fungi-starter").status_code == 200
    assert new_client(app).get("/api/v1/production-profiles/nope").status_code == 404


# ================= source registry =================

SOURCE = {"publisher": "FAO", "publisher_type": "fao", "title": "Edible insects: future prospects for food and feed security",
          "url": "https://example.org/placeholder", "licence_note": "Check reuse terms before copying text."}


def test_sources_are_hidden_until_a_second_reviewer_approves(app):
    anon = new_client(app)
    rev1, rev2 = staff(app, "r1@example.com", "reviewer"), staff(app, "r2@example.com", "reviewer")
    sid = rev1.post("/api/v1/sources", json=SOURCE).json()["id"]
    assert anon.get("/api/v1/sources").json() == []
    assert anon.get(f"/api/v1/sources/{sid}").status_code == 404
    assert len(rev1.get("/api/v1/sources?status=draft").json()) == 1
    # Four-eyes rule: the creator cannot approve their own source.
    assert rev1.patch(f"/api/v1/sources/{sid}", json={"status": "approved"}).status_code == 403
    assert rev2.patch(f"/api/v1/sources/{sid}", json={"status": "approved"}).status_code == 200
    visible = anon.get("/api/v1/sources").json()
    assert [s["id"] for s in visible] == [sid] and visible[0]["status"] == "approved"


def test_admin_may_approve_their_own_source(app):
    admin = staff(app, "admin@example.com", "admin")
    sid = admin.post("/api/v1/sources", json=SOURCE).json()["id"]
    assert admin.patch(f"/api/v1/sources/{sid}", json={"status": "approved"}).status_code == 200


def test_only_staff_can_write_sources_and_values_are_validated(app):
    farmer = signed_in(app, "amina@example.com")
    assert farmer.post("/api/v1/sources", json=SOURCE).status_code == 403
    assert new_client(app).post("/api/v1/sources", json=SOURCE).status_code == 401
    rev = staff(app, "r1@example.com", "reviewer")
    assert rev.post("/api/v1/sources", json={**SOURCE, "publisher_type": "blog"}).status_code == 400
    sid = rev.post("/api/v1/sources", json=SOURCE).json()["id"]
    assert rev.patch(f"/api/v1/sources/{sid}", json={"status": "published"}).status_code == 400
    assert farmer.get("/api/v1/sources?status=draft").json() == []  # the status filter is for staff only
