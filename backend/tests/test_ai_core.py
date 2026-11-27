"""AI core: orchestrator envelope, trust labels, run recording, safety policy, number guard, rate limits."""
import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

import backend.main as m
from backend.ai import orchestrator, provenance, registry
from backend.ai.models import AiRun
from backend.ai.validators.numbers import numbers_in, unsupported_numbers
from backend.ai.validators.safety import REDACTION, redact_in_object, redact_unverified_doses
from backend.core import config, db as database
from backend.core.ratelimit import RateLimiter, limiter
from backend.integrations import bedrock as bedrock_integration
from backend.integrations.bedrock import ModelText

PW = "correct horse battery"


def png():
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), "tan").save(buf, "PNG")
    return buf.getvalue()


def reply(**over):
    data = {
        "identification": {"common_name": "Mealworm larvae", "scientific_name": "Tenebrio molitor", "protein_category": "Insect",
                           "confidence": "Medium", "reasoning": "Matches."},
        "visible_observations": ["Larvae look tan."],
        "user_reported_observations": ["The user reports a damp week."],
        "potential_issues": [{"issue": "Dark patches", "concern_level": "Moderate", "visual_evidence": "Patches on abdomen.",
                              "possible_explanations": ["Pre-pupal darkening"], "confidence": "Low", "recommended_action": "Monitor."}],
        "overall_assessment": "Monitor.", "immediate_actions": ["Check humidity."], "prevention_and_good_practice": ["Keep dry."],
        "expert_or_lab_confirmation": "Ask an expert.", "limitations": "Not a diagnosis.",
    }
    data.update(over)
    return ModelText(json.dumps(data), usage={"inputTokens": 321, "outputTokens": 123})


@pytest.fixture
def api(app_client, monkeypatch):
    holder = {"reply": reply(), "calls": []}

    def fake(content, system_text=None, max_tokens=None):
        holder["calls"].append({"content": content, "system": system_text})
        return holder["reply"]

    monkeypatch.setattr(bedrock_integration, "call_bedrock", fake)
    holder["client"] = app_client
    return holder


def runs():
    with database.SessionLocal() as s:
        return list(s.scalars(select(AiRun).order_by(AiRun.created_at)))


# ---------- envelope and trust labels ----------

def test_analysis_response_keeps_every_original_field_and_adds_the_envelope(api):
    r = api["client"].post("/api/analyze", files={"image": ("a.png", png(), "image/png")}, data={"description": "Damp week, some dark larvae."})
    body = r.json()
    assert r.status_code == 200
    for original in ("success", "model", "input_mode", "analysis"):
        assert original in body
    for added in ("run_id", "capability", "claims", "evidence", "flags"):
        assert added in body
    assert body["capability"] == "protein.identify"


def test_claims_are_labelled_by_where_they_came_from(api):
    body = api["client"].post("/api/analyze", files={"image": ("a.png", png(), "image/png")}, data={"description": "Damp week."}).json()
    by_text = {c["text"]: c["provenance"] for c in body["claims"]}
    assert by_text["Larvae look tan."] == "image_observation"
    assert by_text["The user reports a damp week."] == "user_submitted"
    assert by_text["Check humidity."] == "ai_generated"
    assert any(c["topic"] == "identification" and c["provenance"] == "ai_generated" for c in body["claims"])
    assert any(c["topic"] == "potential_issue" and c["concern_level"] == "Moderate" for c in body["claims"])


def test_the_ai_can_never_produce_a_verified_claim_in_phase_1(api):
    for kwargs in (
        {"files": {"image": ("a.png", png(), "image/png")}},
        {"data": {"description": "Pale larvae since Monday, slow."}},
    ):
        body = api["client"].post("/api/analyze", **kwargs).json()
        assert all(c["provenance"] != "verified" for c in body["claims"])
        assert body["evidence"]["passages_retrieved"] == 0
        assert "No supporting sources" in body["evidence"]["note"]


def test_text_only_claims_never_say_image_observation(api):
    api["reply"] = reply(visible_observations=["Dark patches are visible."])
    body = api["client"].post("/api/analyze", data={"description": "My larvae have dark patches."}).json()
    assert all(c["provenance"] != "image_observation" for c in body["claims"])


def test_guide_response_gains_claims_and_keeps_old_fields(api, monkeypatch):
    monkeypatch.setattr(bedrock_integration, "call_bedrock", lambda *a, **k: ModelText("Keep the bins dry.", usage={"inputTokens": 5, "outputTokens": 6}))
    body = api["client"].post("/api/farmer-guidance", data={"question": "How do I keep bins dry?"}).json()
    assert body["guidance"] == "Keep the bins dry." and body["success"] is True and "model" in body
    assert body["capability"] == "guide.answer"
    assert body["claims"] == [{"text": "Keep the bins dry.", "provenance": "ai_generated", "topic": "guidance"}]


def test_provenance_rejects_unknown_labels():
    with pytest.raises(ValueError):
        provenance.claim("x", "definitely_true")
    assert provenance.claim("x", "computed", inputs={"a": 1})["inputs"] == {"a": 1}


# ---------- run recording ----------

def test_each_ai_call_is_recorded_without_prompt_or_answer_text(api):
    body = api["client"].post("/api/analyze", data={"description": "Larvae look pale and slow today."}).json()
    [run] = runs()
    assert str(run.id) == body["run_id"] and run.capability_id == "protein.identify"
    assert run.input_mode == "text_only" and run.status == "ok"
    assert run.input_tokens == 321 and run.output_tokens == 123 and run.latency_ms is not None
    assert run.prompt_version == "vision@1" and run.model_id == config.BEDROCK_MODEL_ID
    stored = json.dumps({c.name: str(getattr(run, c.name)) for c in AiRun.__table__.columns})
    assert "pale and slow" not in stored and "Mealworm" not in stored  # no prompt or answer text


def test_refused_requests_are_recorded_as_refused(api):
    assert api["client"].post("/api/analyze", data={}).status_code == 400
    [run] = runs()
    assert run.status == "refused" and run.capability_id == "protein.identify"


def test_upstream_failures_are_recorded_as_errors(api, monkeypatch):
    from botocore.exceptions import ClientError

    def boom(*a, **k):
        raise ClientError({"Error": {"Code": "ThrottlingException", "Message": "slow down"}}, "Converse")

    monkeypatch.setattr(bedrock_integration, "call_bedrock", boom)
    assert api["client"].post("/api/analyze", data={"description": "Larvae look pale and slow today."}).status_code == 502
    assert [r.status for r in runs()] == ["error"]


def test_signed_in_users_are_linked_to_their_runs(api):
    c = api["client"]
    token = c.post("/api/v1/auth/register", json={"email": "a@example.com", "password": PW, "display_name": "A", "role": "farmer"}).json()
    r = c.post("/api/analyze", data={"description": "Larvae look pale and slow today."}, headers={"Authorization": f"Bearer {token['access_token']}"})
    assert r.status_code == 200
    assert str(runs()[-1].user_id) == token["user"]["id"]
    c.post("/api/analyze", data={"description": "Larvae look pale and slow today."})  # anonymous
    assert runs()[-1].user_id is None


def test_a_recording_failure_never_breaks_the_users_request(api, monkeypatch):
    def broken():
        raise RuntimeError("database is down")

    monkeypatch.setattr(database, "SessionLocal", broken)
    r = api["client"].post("/api/analyze", data={"description": "Larvae look pale and slow today."})
    assert r.status_code == 200 and r.json()["success"] is True


# ---------- registry ----------

def test_registry_has_the_two_existing_capabilities_and_rejects_duplicates():
    assert {c.id for c in registry.all_capabilities()} >= {"protein.identify", "guide.answer"}
    assert registry.get("protein.identify").prompt_version == "vision@1"
    with pytest.raises(KeyError):
        registry.get("nope")
    with pytest.raises(ValueError):
        registry.register(registry.PROTEIN_IDENTIFY)


@pytest.mark.anyio
async def test_orchestrator_rejects_unknown_capabilities():
    async def handler():
        return orchestrator.CapabilityResult(payload={})

    with pytest.raises(KeyError):
        await orchestrator.execute("nope", user_id=None, handler=handler)


# ---------- safety policy: no unverified agrochemical doses ----------

@pytest.mark.parametrize("line", [
    "Apply 50 kg of DAP per acre at planting.",
    "- Mix 20 ml of insecticide per 20 litres of water.",
    "2. Spray the fungicide at 2.5 g per litre every 10 days.",
    "Use 100 kg/ha of urea as top dressing.",
    "Broadcast 3 bags of NPK per hectare.",
    "Apply CAN at 100 kg per acre as top dressing.",
    "Use 5 litres of herbicide per hectare.",
])
def test_doses_for_agrochemicals_are_withheld(line):
    cleaned, n = redact_unverified_doses(f"Intro line.\n{line}\nClosing line.")
    assert n == 1 and REDACTION in cleaned and line not in cleaned
    assert cleaned.startswith("Intro line.") and cleaned.endswith("Closing line.")


@pytest.mark.parametrize("line", [
    "Feed 2 kg of bran per tray each week.",  # not an agrochemical
    "Keep the bins at 28 degrees and 60 percent humidity.",
    "Ask an extension officer about fertiliser options and follow the label.",  # agrochemical word but no dose
    "Harvest after 40 days.",
    "Use about 1 kg of manure per square metre.",  # manure is not a regulated agrochemical here
    "You can plant 20 kg of seed per acre.",  # the ordinary word "can" is not an agrochemical
    "Pests can spread quickly, so check 2 times per week.",
])
def test_ordinary_guidance_is_not_touched(line):
    cleaned, n = redact_unverified_doses(line)
    assert (cleaned, n) == (line, 0)


def test_redaction_walks_nested_analysis_objects():
    counter = [0]
    cleaned = redact_in_object({"a": ["Apply 50 kg of DAP per acre."], "b": {"c": "Fine."}, "d": 3}, counter)
    assert counter[0] == 1 and REDACTION in cleaned["a"][0] and cleaned["b"]["c"] == "Fine." and cleaned["d"] == 3


def test_guide_withholds_doses_and_flags_it_and_tells_the_model_the_rule(api, monkeypatch):
    seen = {}

    def fake(content, system_text=None, max_tokens=None):
        seen["system"] = system_text
        return ModelText("Plant early.\nApply 50 kg of DAP per acre.\nWeed regularly.")

    monkeypatch.setattr(bedrock_integration, "call_bedrock", fake)
    body = api["client"].post("/api/farmer-guidance", data={"question": "How should I fertilise beans?"}).json()
    assert "50 kg" not in body["guidance"] and REDACTION in body["guidance"]
    assert body["flags"] == ["unverified_dose_withheld"]
    assert "REGULATED CONTENT RULE" in seen["system"] and seen["system"].startswith("You are ProteinAI Farmer Guide")


def test_vision_output_also_withholds_doses(api):
    api["reply"] = reply(immediate_actions=["Spray insecticide at 20 ml per 20 litres."])
    body = api["client"].post("/api/analyze", files={"image": ("a.png", png(), "image/png")}).json()
    assert REDACTION in body["analysis"]["immediate_actions"][0] and "unverified_dose_withheld" in body["flags"]


# ---------- number guard ----------

def test_number_guard_finds_numbers_that_have_no_support():
    assert numbers_in("KES 310 per kg") == {"310"}
    assert numbers_in("21.0 g and 21 g and 21,0 g") == {"21"}  # equal values are one number
    assert unsupported_numbers("Break-even is KES 310 per kg", "Total cost 31000 over 100 kg. Break-even 310") == set()
    assert unsupported_numbers("Protein is 21 g per 100 g", "The sample was dried.") == {"21", "100"}
    assert unsupported_numbers("Protein is 21.0 g", "Table: 21 g protein") == set()  # 21.0 equals 21
    assert unsupported_numbers("No numbers here", "anything") == set()


# ---------- rate limits ----------

def test_rate_limiter_window_logic():
    rl = RateLimiter()
    rl.enabled = True
    assert [rl.check("k", 3, 100, now=t) for t in (0, 1, 2)] == [None, None, None]
    wait = rl.check("k", 3, 100, now=3)
    assert wait and 1 <= wait <= 60
    assert rl.check("k", 3, 100, now=61) is None  # the minute window has passed
    assert rl.check("other", 3, 100, now=3) is None  # keys are independent


def test_daily_cap_applies():
    rl = RateLimiter()
    rl.enabled = True
    for t in range(5):
        assert rl.check("k", 100, 5, now=t * 100) is None
    assert rl.check("k", 100, 5, now=600) is not None
    assert rl.check("k", 100, 5, now=86401 + 100) is None


def test_ai_endpoints_return_429_with_retry_after(api, monkeypatch):
    limiter.enabled = True
    monkeypatch.setattr(config, "AI_LIMIT_ANON_PER_MIN", 2)
    c = api["client"]
    data = {"description": "Larvae look pale and slow today."}
    assert [c.post("/api/analyze", data=data).status_code for _ in range(2)] == [200, 200]
    r = c.post("/api/analyze", data=data)
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1
    assert c.post("/api/farmer-guidance", data={"question": "How do I keep bins dry?"}).status_code == 429  # same anonymous bucket
    assert c.get("/api/health").status_code == 200  # health is never limited


def test_signed_in_users_have_their_own_higher_bucket(api, monkeypatch):
    limiter.enabled = True
    monkeypatch.setattr(config, "AI_LIMIT_ANON_PER_MIN", 1)
    monkeypatch.setattr(config, "AI_LIMIT_USER_PER_MIN", 3)
    c = api["client"]
    token = c.post("/api/v1/auth/register", json={"email": "a@example.com", "password": PW, "display_name": "A", "role": "farmer"}).json()["access_token"]
    data = {"description": "Larvae look pale and slow today."}
    codes = [c.post("/api/analyze", data=data, headers={"Authorization": f"Bearer {token}"}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    assert c.post("/api/analyze", data=data).status_code == 200  # the anonymous bucket is separate and untouched


def test_auth_endpoints_are_rate_limited(app_client, monkeypatch):
    limiter.enabled = True
    monkeypatch.setattr(config, "AUTH_LIMIT_PER_MIN", 3)
    codes = [app_client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "nope nope nope"}).status_code for _ in range(5)]
    assert codes[:3] == [401, 401, 401] and codes[3:] == [429, 429]


def test_forwarded_header_is_ignored_unless_proxy_is_trusted(api, monkeypatch):
    limiter.enabled = True
    monkeypatch.setattr(config, "AI_LIMIT_ANON_PER_MIN", 1)
    c = api["client"]
    data = {"description": "Larvae look pale and slow today."}
    assert c.post("/api/analyze", data=data, headers={"x-forwarded-for": "1.1.1.1"}).status_code == 200
    # A client cannot dodge the limit by inventing a header.
    assert c.post("/api/analyze", data=data, headers={"x-forwarded-for": "2.2.2.2"}).status_code == 429
    monkeypatch.setattr(config, "TRUST_PROXY_HEADERS", True)
    assert c.post("/api/analyze", data=data, headers={"x-forwarded-for": "3.3.3.3"}).status_code == 200


def test_refresh_and_logout_are_not_rate_limited_so_shared_networks_cannot_lock_people_out(app_client, monkeypatch):
    limiter.enabled = True
    monkeypatch.setattr(config, "AUTH_LIMIT_PER_MIN", 2)
    assert app_client.post("/api/v1/auth/register", json={"email": "a@example.com", "password": PW, "display_name": "A", "role": "farmer"}).status_code == 201
    for _ in range(6):
        app_client.post("/api/v1/auth/refresh")  # fails or succeeds, but is never answered with 429
    codes = {app_client.post("/api/v1/auth/refresh").status_code for _ in range(5)} | {app_client.post("/api/v1/auth/logout").status_code for _ in range(5)}
    assert 429 not in codes


def test_number_guard_ignores_thousands_separators():
    assert numbers_in("KES 33,500 and 1,250.50") == {"33500", "1250.5"}
    assert unsupported_numbers("Total cost is KES 33,500.", "Total cost: 33500.00 KES") == set()
    assert unsupported_numbers("Costs fall by 15 percent", "Total cost: 33500") == {"15"}
