"""Field-guide profile: shape, cleaning, dose withholding and input checks. Bedrock is always mocked."""
import json
import pytest
from fastapi.testclient import TestClient
from backend.integrations import bedrock as bedrock_integration
from backend.integrations.bedrock import ModelText

REPLY = {
    "overview": "Soybean is a legume grown for protein-rich beans.",
    "varieties": [{"name": "SC Squire", "type": "medium maturing", "notes": "Suits mid-altitude areas.", "suited_areas": "Western Kenya", "soil": "Loam", "best_for": "Food"}, {"name": "", "notes": "dropped"}],
    "where_it_does_well": {"climate": ["Warm, with about 500 mm of rain in the season."], "regions": ["Western Kenya"]},
    "medium_label": "Soils",
    "medium_advice": ["Well-drained loams with a pH of about 6 to 6.8."],
    "avoid": ["Waterlogged clay."],
    "growing_practice": ["Plant at the start of the rains."],
    "recommendations": ["Use certified seed."],
    "location_advice": ["Kisumu: check the short rains window."],
    "common_problems": ["Rust in humid seasons."],
    "uses_and_markets": ["Feed and food."],
    "things_to_verify": ["Do a soil test."],
    "where_to_get_seed_or_stock": ["Certified seed stockists."],
    "for_consumers": ["Buy clean, dry beans."],
}


@pytest.fixture
def client(app_client):
    return TestClient(app_client.app)


def mock(monkeypatch, reply):
    seen = {}

    def fake(content, system_text, max_tokens=1600):
        seen["prompt"] = content[0]["text"]
        return ModelText(reply if isinstance(reply, str) else json.dumps(reply))
    monkeypatch.setattr(bedrock_integration, "call_bedrock", fake)
    return seen


def test_profile_is_returned_and_cleaned(client, monkeypatch):
    seen = mock(monkeypatch, REPLY)
    r = client.post("/api/v1/ai/knowledge/profile", json={"name": "Soybean", "location": "Kisumu"})
    assert r.status_code == 200, r.text
    d = r.json()
    p = d["profile"]
    assert [v["name"] for v in p["varieties"]] == ["SC Squire"]
    assert p["varieties"][0]["soil"] == "Loam" and p["varieties"][0]["suited_areas"] == "Western Kenya" and p["varieties"][0]["best_for"] == "Food"
    assert p["where_to_get_seed_or_stock"] == ["Certified seed stockists."] and p["for_consumers"] == ["Buy clean, dry beans."]
    assert p["regions"] == ["Western Kenya"] and p["medium_label"] == "Soils"
    assert d["capability"] == "knowledge.profile"
    assert all(c["provenance"] == "ai_generated" for c in d["claims"])
    assert "Kisumu" in seen["prompt"] and "Soybean" in seen["prompt"]


def test_unknown_medium_label_falls_back(client, monkeypatch):
    mock(monkeypatch, {**REPLY, "medium_label": "Anything"})
    assert client.post("/api/v1/ai/knowledge/profile", json={"name": "Soybean"}).json()["profile"]["medium_label"] == "Soils"


def test_doses_are_withheld(client, monkeypatch):
    mock(monkeypatch, {**REPLY, "recommendations": ["Apply 50 kg/acre of DAP fertiliser at planting.", "Use certified seed."]})
    d = client.post("/api/v1/ai/knowledge/profile", json={"name": "Soybean"}).json()
    assert not any("50 kg" in x for x in d["profile"]["recommendations"])
    assert "unverified_dose_withheld" in d["flags"]


def test_unreadable_reply_is_a_clean_error(client, monkeypatch):
    mock(monkeypatch, "not json at all")
    assert client.post("/api/v1/ai/knowledge/profile", json={"name": "Soybean"}).status_code == 502


def test_input_is_validated(client, monkeypatch):
    mock(monkeypatch, REPLY)
    assert client.post("/api/v1/ai/knowledge/profile", json={"name": "x"}).status_code == 422
    assert client.post("/api/v1/ai/knowledge/profile", json={"name": "Soybean", "location": "k" * 201}).status_code == 422
