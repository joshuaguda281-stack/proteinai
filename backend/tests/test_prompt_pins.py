"""Pins the exact wording of the scientific prompts and standard limitations.

These hashes were taken before the Phase 1 refactor. If one fails, prompt text changed.
Change a prompt on purpose by updating its hash here in the same commit, and say why.
"""
import hashlib
import json

from backend.ai.prompts import vision

PINS = {
    "VISION_SYSTEM": "1784f77d27f132c8fa667991e2935278b4efe735f1c81f3e5b16b1cd5a6c6389",
    "TEXT_ONLY_ADDENDUM": "12931583834bd82ec5ba0103a6ded40135ea6de3ea69ace0e89ebb9c1d0c8ef7",
    "IMAGE_AND_TEXT_ADDENDUM": "150d9647e483bdceb2dcb4e07257d46df2da58a3375a7c6843a0f358e0eb386e",
    "PROMPT_IMAGE_ONLY": "bf6c600ba05d32d6da1a44d75363fa86e5ebb4ad4b730c79c6241faad9c7f613",
    "PROMPT_TEXT_ONLY": "817fb36e6db140407157e136755bfc1f1305b97984843e0d8fe3e78ec4be6b9c",
    "PROMPT_IMAGE_AND_TEXT": "18730fcaad0bc53f443750847435c52b07a441386c89bd3546d9a60817c1f80a",
    "STANDARD_LIMITATIONS": "fc48fc319e235376938878b5c3ca75f937253d37eec4ab0552573ec042b56bde"
}


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def test_vision_system_prompt_unchanged():
    assert sha(vision.VISION_SYSTEM) == PINS["VISION_SYSTEM"]


def test_mode_addenda_unchanged():
    assert sha(vision.TEXT_ONLY_ADDENDUM) == PINS["TEXT_ONLY_ADDENDUM"]
    assert sha(vision.IMAGE_AND_TEXT_ADDENDUM) == PINS["IMAGE_AND_TEXT_ADDENDUM"]


def test_built_prompts_unchanged():
    build = vision.build_analysis_prompt
    assert sha(build("image_only", "Mealworms (Tenebrio molitor)", "Kenya", "")) == PINS["PROMPT_IMAGE_ONLY"]
    assert sha(build("text_only", "Duckweed", "Kenya", "Leaves look yellow in the pond.")) == PINS["PROMPT_TEXT_ONLY"]
    assert sha(build("image_and_text", "Duckweed", "Kenya", "Leaves look yellow in the pond.")) == PINS["PROMPT_IMAGE_AND_TEXT"]


def test_standard_limitations_unchanged():
    assert sha(json.dumps(vision.STANDARD_LIMITATIONS, sort_keys=True)) == PINS["STANDARD_LIMITATIONS"]


# ---- Farmer Guide prompts (taken from the original code before the refactor) ----
GUIDE_PROMPT_SHA = "6b589ce6c1666b2e3a495e699194cdda57ccb62c79375d8684ee3940dd30af39"
GUIDE_SYSTEM_BASE_SHA = "0f9b5371e8b2b910b619761621cf5344bd48eabfb663408ee1bdfb6fb3264358"


def test_guide_prompt_and_system_base_unchanged(monkeypatch):
    from fastapi.testclient import TestClient

    import backend.main as m
    from backend.integrations import bedrock as bedrock_integration

    seen = {}

    def fake(content, system_text=None, max_tokens=None):
        seen.update(prompt=content[0]["text"], system=system_text, max_tokens=max_tokens)
        return "ok"

    monkeypatch.setattr(bedrock_integration, "call_bedrock", fake)
    r = TestClient(m.app).post(
        "/api/farmer-guidance",
        data={"question": "How do I keep mealworm bins dry?", "protein_type": "Mealworms",
              "location": "Kisumu, Kenya", "production_stage": "Production"},
    )
    assert r.status_code == 200
    assert sha(seen["prompt"]) == GUIDE_PROMPT_SHA
    # Additional rules may be appended to the system text, but the original text must stay as its start.
    original_len = len(seen["system"])
    for cut in range(original_len, 0, -1):
        if sha(seen["system"][:cut]) == GUIDE_SYSTEM_BASE_SHA:
            break
    else:
        raise AssertionError("original Farmer Guide system text no longer present at the start")
    assert seen["max_tokens"] == 1300
