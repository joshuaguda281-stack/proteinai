"""Farm plan endpoints: allocation, saving, ownership, assumptions and deletion. No AI calls."""
import pytest
from fastapi.testclient import TestClient

PW = "correct horse battery"


@pytest.fixture
def app(app_client):
    return app_client.app


def person(app, email, role="farmer"):
    c = TestClient(app)
    r = c.post("/api/v1/auth/register", json={"email": email, "password": PW, "display_name": "T", "role": role})
    assert r.status_code == 201, r.text
    c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return c


BODY = {
    "name": "Season 1", "total_area_value": 20, "area_unit": "acre", "reserve_percent": 10,
    "enterprises": [{"name": "Tilapia", "weight": 3}, {"name": "Chicken", "weight": 1}],
}


def test_allocate_is_computed_and_sums_to_total(app):
    c = person(app, "a@x.com")
    r = c.post("/api/v1/farm-plans/allocate", json={"total_area_value": 20, "area_unit": "acre", "reserve_percent": 10, "enterprises": BODY["enterprises"]})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["provenance"] == "computed"
    assert round(d["reserve"] + sum(p["area"] for p in d["plots"]), 2) == 20


def test_allocate_rejects_non_area_unit(app):
    c = person(app, "a@x.com")
    r = c.post("/api/v1/farm-plans/allocate", json={"total_area_value": 5, "area_unit": "kg", "enterprises": BODY["enterprises"]})
    assert r.status_code == 400


def test_roles_are_enforced(app):
    consumer = person(app, "c@x.com", "consumer")
    assert consumer.get("/api/v1/farm-plans").status_code == 403
    assert TestClient(app).get("/api/v1/farm-plans").status_code in (401, 403)


def test_save_list_get_delete(app):
    c = person(app, "a@x.com")
    r = c.post("/api/v1/farm-plans", json=BODY)
    assert r.status_code == 201, r.text
    plan = r.json()
    assert [a["kind"] for a in plan["allocations"]] == ["enterprise", "enterprise", "reserve"]
    assert round(sum(a["area"] for a in plan["allocations"]), 2) == 20
    listed = c.get("/api/v1/farm-plans").json()
    assert len(listed) == 1 and listed[0]["enterprises"] == 2
    assert c.get(f"/api/v1/farm-plans/{plan['id']}").status_code == 200
    assert c.delete(f"/api/v1/farm-plans/{plan['id']}").status_code == 204
    assert c.get("/api/v1/farm-plans").json() == []


def test_other_farmers_plan_looks_missing(app):
    owner, other = person(app, "a@x.com"), person(app, "b@x.com")
    pid = owner.post("/api/v1/farm-plans", json=BODY).json()["id"]
    assert other.get(f"/api/v1/farm-plans/{pid}").status_code == 404
    assert other.delete(f"/api/v1/farm-plans/{pid}").status_code == 404
    assert other.get("/api/v1/farm-plans").json() == []


def test_area_needed_when_no_farm(app):
    c = person(app, "a@x.com")
    body = {k: v for k, v in BODY.items() if k not in ("total_area_value", "area_unit")}
    assert c.post("/api/v1/farm-plans", json=body).status_code == 400


def test_assumptions_drive_the_summary(app):
    c = person(app, "a@x.com")
    plan = c.post("/api/v1/farm-plans", json=BODY).json()
    ent = plan["allocations"][0]
    r = c.put(
        f"/api/v1/farm-plans/{plan['id']}/allocations/{ent['id']}/assumptions",
        json={"cost_lines": [{"category": "Feed", "amount": 1000, "basis": "per_area"}, {"category": "Labour", "amount": 5000}],
              "yield_per_area": 100, "yield_unit": "kg", "price": 300},
    )
    assert r.status_code == 200, r.text
    s = next(a for a in r.json()["allocations"] if a["id"] == ent["id"])["summary"]
    area = ent["area"]
    assert s["total_cost_minor"] == round((1000 * area + 5000) * 100)
    assert r.json()["totals"]


def test_assumptions_validation(app):
    c = person(app, "a@x.com")
    plan = c.post("/api/v1/farm-plans", json=BODY).json()
    base = f"/api/v1/farm-plans/{plan['id']}/allocations"
    ent, reserve = plan["allocations"][0], plan["allocations"][-1]
    assert c.put(f"{base}/{ent['id']}/assumptions", json={"yield_per_area": 5}).status_code == 400  # no unit
    assert c.put(f"{base}/{ent['id']}/assumptions", json={"yield_per_area": 5, "yield_unit": "acre"}).status_code == 400
    assert c.put(f"{base}/{reserve['id']}/assumptions", json={}).status_code == 404


def test_cost_explanation_needs_costs_first(app):
    c = person(app, "a@x.com")
    pid = c.post("/api/v1/farm-plans", json=BODY).json()["id"]
    assert c.post("/api/v1/ai/farmer/cost", json={"plan_id": pid}).status_code == 400
