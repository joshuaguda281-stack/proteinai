"""Nutrition, health and cooking card: shape, safety rules, labels and caching. Bedrock is always mocked."""
import json
import pytest
from fastapi.testclient import TestClient
from backend.ai.capabilities import nutrition_health
from backend.integrations import bedrock as bedrock_integration
from backend.integrations.bedrock import ModelText

REPLY = {
    "category": "legume", "basis": "dry_matter",
    "protein_percent": {"low": 35, "high": 40}, "energy_kcal_per_100g": {"low": 400, "high": 450},
    "fat_percent": {"low": 18, "high": 22}, "carbohydrate_percent": {"low": 25, "high": 30}, "fibre_percent": {"low": 9, "high": 12},
    "protein_by_form": [{"form": "dry beans", "protein_percent": {"low": 35, "high": 40}}, {"form": "cooked beans", "protein_percent": {"low": 15, "high": 18}},
                        {"form": "bad", "protein_percent": {"low": 500, "high": 900}}],
    "protein_quality": "Contains all essential amino acids.",
    "key_nutrients": ["Iron", "Lowers cholesterol"],
    "nutritional_benefits": ["Is a source of protein", "Cures diabetes"],
    "cooking_methods": [{"method": "Boiling", "how": "Soak overnight, then boil until soft.", "tip": "Throw away the soaking water."},
                        {"method": "Miracle tea", "how": "Drink daily to treat cancer.", "tip": ""}],
    "preparation_safety": ["Cook thoroughly to break down anti-nutrients."],
    "who_should_be_careful": ["People with a soy allergy.", "It cures thyroid problems."],
    "talk_to_a_health_worker": ["If you have a thyroid condition, ask before eating a lot of soy."],
    "confidence": "High", "estimate_note": "Values vary by variety.",
}


@pytest.fixture(autouse=True)
def reset():
    nutrition_health.clear_cache()
    yield
    nutrition_health.clear_cache()


@pytest.fixture
def client(app_client):
    return TestClient(app_client.app)


def mock(monkeypatch, reply):
    calls = []

    def fake(content, system_text, max_tokens=1600):
        calls.append(content[0]["text"])
        return ModelText(reply if isinstance(reply, str) else json.dumps(reply))
    monkeypatch.setattr(bedrock_integration, "call_bedrock", fake)
    return calls


def test_card_has_protein_benefits_cooking_and_health_worker_advice(client, monkeypatch):
    mock(monkeypatch, REPLY)
    r = client.post("/api/v1/ai/knowledge/nutrition", json={"name": "Soybean", "scientific_name": "Glycine max"})
    assert r.status_code == 200, r.text
    d = r.json()
    n = d["nutrition"]
    assert d["capability"] == "knowledge.nutrition"
    assert n["protein_percent"] == {"low": 35.0, "high": 40.0} and n["basis"] == "dry_matter"
    assert [f["form"] for f in n["protein_by_form"]] == ["dry beans", "cooked beans"]  # an impossible range is dropped
    assert [m["method"] for m in n["cooking_methods"]] == ["Boiling"]  # a treatment claim is dropped
    assert n["talk_to_a_health_worker"][0].startswith("If you are pregnant")  # fixed line always first
    assert any("thyroid" in t for t in n["talk_to_a_health_worker"])  # conditions may be named when advising to see a health worker
    assert n["not_medical_advice"].startswith("This is not advice from a health practitioner")
    assert "AI estimate" in n["estimate_label"]
    assert all(c["provenance"] == "ai_generated" for c in d["claims"])


def test_health_claims_are_removed_and_confidence_is_capped(client, monkeypatch):
    mock(monkeypatch, REPLY)
    d = client.post("/api/v1/ai/knowledge/nutrition", json={"name": "Soybean"}).json()
    n = d["nutrition"]
    assert n["nutritional_benefits"] == ["Is a source of protein"]
    assert n["key_nutrients"] == ["Iron"]
    assert not any("cures" in t for t in n["who_should_be_careful"])
    assert n["confidence"] == "Medium"
    assert "health_claim_removed" in d["flags"]


def test_allergy_note_follows_the_category(client, monkeypatch):
    mock(monkeypatch, {**REPLY, "category": "insect"})
    n = client.post("/api/v1/ai/knowledge/nutrition", json={"name": "Crickets"}).json()["nutrition"]
    assert "shellfish" in n["who_should_be_careful"][0]


def test_no_protein_value_means_no_card(client, monkeypatch):
    mock(monkeypatch, {**REPLY, "protein_percent": None})
    assert client.post("/api/v1/ai/knowledge/nutrition", json={"name": "Soybean"}).status_code == 502
    mock(monkeypatch, "not json")
    assert client.post("/api/v1/ai/knowledge/nutrition", json={"name": "Soybean"}).status_code == 502


def test_same_food_is_cached(client, monkeypatch):
    calls = mock(monkeypatch, REPLY)
    client.post("/api/v1/ai/knowledge/nutrition", json={"name": "Soybean"})
    again = client.post("/api/v1/ai/knowledge/nutrition", json={"name": " soybean "}).json()
    assert len(calls) == 1 and again["cached"] is True


def test_input_is_validated(client, monkeypatch):
    mock(monkeypatch, REPLY)
    assert client.post("/api/v1/ai/knowledge/nutrition", json={"name": "x"}).status_code == 422
    assert client.post("/api/v1/ai/knowledge/nutrition", json={"name": "y" * 161}).status_code == 422
