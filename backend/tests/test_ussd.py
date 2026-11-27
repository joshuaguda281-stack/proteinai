"""USSD callback: navigation, validation, sessions, limits and safety. Bedrock is always mocked."""
import logging
import time
import pytest
from fastapi.testclient import TestClient
from backend.api import ussd as ussd_api
from backend.core import config
from backend.core.ratelimit import limiter
from backend.domains.ussd import guidance
from backend.domains.ussd.session import SessionStore, UssdSession
from backend.integrations import bedrock as bedrock_integration
from backend.integrations.bedrock import ModelText

PHONE = "+254712345678"
MAIN = ("CON PROTEINAI FARMER SERVICES\n1. Crop guidance\n2. Market prices\n3. Production costs\n4. Farm progress\n"
        "5. Greenhouse advice\n6. Harvest and storage\n0. Exit")


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    ussd_api.store.clear()
    guidance.clear()
    monkeypatch.setattr(config, "USSD_ENABLED", True)
    monkeypatch.setattr(config, "USSD_CALLBACK_SECRET", "")
    monkeypatch.setattr(config, "USSD_SERVICE_CODE", "")
    monkeypatch.setattr(config, "USSD_ALLOWED_IPS", [])
    yield
    ussd_api.store.clear()
    guidance.clear()


@pytest.fixture
def model(monkeypatch):
    calls = []

    def fake(content, system_text="", max_tokens=1600):
        calls.append(content[0]["text"])
        return ModelText("Keep the **larvae** warm and dry. Feed them fresh waste daily. Remove any wet or smelly material.")
    monkeypatch.setattr(bedrock_integration, "call_bedrock", fake)
    return calls


@pytest.fixture
def client(app_client):
    return TestClient(app_client.app)


def dial(client, text="", session="ATUid_1", phone=PHONE, code="*384*1#", **extra):
    return client.post("/api/ussd", data={"sessionId": session, "serviceCode": code, "phoneNumber": phone, "text": text, **extra})


def walk(client, *inputs, session="ATUid_1"):
    """Send the inputs one by one the way the gateway does (text is the whole path joined by *). Returns the last body."""
    path, body = [], dial(client, "", session=session).text
    for i in inputs:
        path.append(str(i))
        body = dial(client, "*".join(path), session=session).text
    return body


# ---------- menu and navigation ----------
def test_first_dial_shows_the_exact_main_menu(client):
    r = dial(client)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    assert r.text == MAIN


def test_guidance_path_and_back_navigation(client, model):
    assert walk(client, 1).startswith("CON Crop guidance\n1. Black soldier fly")
    assert walk(client, 1, 1, session="B").startswith("CON Black soldier fly\n1. Getting started")
    answer = walk(client, 1, 1, 1, session="C")
    assert answer.startswith("CON ") and "larvae" in answer and "**" not in answer
    assert answer.rstrip().endswith("0. Back\n00. Menu")
    assert walk(client, 1, 1, 1, 0, session="D").startswith("CON Black soldier fly\n1. Getting started")
    assert walk(client, 1, 1, 0, session="E").startswith("CON Crop guidance")
    assert walk(client, 1, 1, 0, 0, session="E2") == MAIN
    assert walk(client, 1, 1, 1, "00", session="F") == MAIN


def test_exit_ends_the_session_and_it_cannot_be_continued(client):
    dial(client)
    r = dial(client, "0")
    assert r.text.startswith("END ") and "Goodbye" in r.text
    assert len(ussd_api.store) == 0
    again = dial(client, "0*1")
    assert again.text.startswith("CON ") and "xpired" in again.text


def test_back_from_main_exits_only_with_zero(client):
    assert dial(client).text == MAIN
    assert dial(client, "0").text.startswith("END")


def test_unavailable_data_is_never_made_up(client):
    for choice, phrase in ((2, "prices have not been provided"), (3, "cost data has not been provided"), (4, "progress records have not been provided")):
        body = walk(client, choice, session=f"S{choice}")
        assert phrase in body and body.startswith("CON ")
        assert not any(ch.isdigit() for ch in body.replace("0. Back", "").replace("00. Menu", "")), body
    assert "No greenhouse sensor readings have been provided" in walk(client, 5, 4, session="G")


def test_greenhouse_and_harvest_flows(client, model):
    assert "Temperature and humidity" in walk(client, 5, session="G1")
    assert walk(client, 5, 1, session="G2").startswith("CON ")
    assert "Storage" in walk(client, 6, 3, session="H1")
    assert walk(client, 6, 3, 2, session="H2").startswith("CON ")
    assert any("greenhouse" in c for c in model) and any("stored after harvest" in c for c in model)


def test_every_reachable_screen_fits_the_limit(client, model, monkeypatch):
    monkeypatch.setattr(bedrock_integration, "call_bedrock", lambda *a, **k: ModelText("word " * 400))
    seen = 0
    frontier = [[]]
    for depth in range(5):
        nxt = []
        for path in frontier:
            for choice in ["1", "2", "3", "4", "5", "6", "0", "00", "9", "x"]:
                p = path + [choice]
                sid = f"W{abs(hash(tuple(p)))}"
                limiter.reset()
                dial(client, "", session=sid)
                body = ""
                for i in range(len(p)):
                    r = dial(client, "*".join(p[: i + 1]), session=sid)
                    body = r.text
                    if body.startswith("END"):
                        break
                assert len(body) <= config.USSD_MAX_CHARS, (p, len(body), body)
                assert body.startswith(("CON ", "END "))
                seen += 1
                if body.startswith("CON") and choice in "123456" and len(choice) == 1:
                    nxt.append(p)
        frontier = nxt[:40]
    assert seen > 300


def test_long_answers_are_paged(client, model, monkeypatch):
    monkeypatch.setattr(bedrock_integration, "call_bedrock", lambda *a, **k: ModelText(("Water the bed lightly each morning. " * 12)))
    first = walk(client, 1, 1, 1)
    assert first.startswith("CON 1/") and "1. More" in first
    second = dial(client, "1*1*1*1").text
    assert second.startswith("CON 2/")
    # "1" on the last page is not "More"
    text, n = second, 1
    while "1. More" in text:
        n += 1
        text = dial(client, "1*1*1" + "*1" * n).text
    assert "1. More" not in text and text.endswith("00. Menu")


# ---------- invalid input and sessions ----------
@pytest.mark.parametrize("bad", ["7", "9", "abc", "1.5", "-1", "000", "99"])
def test_invalid_choice_keeps_the_screen(client, bad):
    dial(client)
    r = dial(client, bad if bad.isdigit() else "9")  # non-digits are rejected by validation in the next test
    assert r.text.startswith("CON ") and "Invalid" in r.text and "PROTEINAI FARMER SERVICES" in r.text


def test_non_menu_characters_are_rejected_as_a_bad_request(client):
    for bad in ("1*abc", "<script>", "1;2", "1 2", "1*" * 120):
        r = dial(client, bad)
        assert r.status_code == 200 and r.text == "END Invalid request.", bad


def test_empty_and_missing_fields(client):
    assert client.post("/api/ussd", data={}).text == "END Invalid request."
    assert dial(client, session="").text == "END Invalid request."
    assert dial(client, phone="not-a-phone").text == "END Invalid request."
    assert dial(client, code="abc").text == "END Invalid request."
    assert dial(client, session="bad id!").text == "END Invalid request."
    assert client.post("/api/ussd", json={"text": ""}).text == "END Invalid request."


def test_empty_segment_is_an_invalid_choice(client):
    dial(client)
    dial(client, "1")
    assert "Invalid" in dial(client, "1*").text


def test_expired_session_starts_again(client):
    r = dial(client, "1*1", session="never-seen")
    assert r.text.startswith("CON ") and "PROTEINAI FARMER SERVICES" in r.text and "xpired" in r.text and len(r.text) <= config.USSD_MAX_CHARS


def test_session_times_out_after_idle(client):
    dial(client)
    ussd_api.store.ttl = -1
    try:
        assert "xpired" in dial(client, "1").text
    finally:
        ussd_api.store.ttl = config.USSD_SESSION_TTL_SECONDS


def test_repeated_callback_is_not_applied_twice(client, model):
    dial(client)
    first = dial(client, "1").text
    assert dial(client, "1").text == first  # the gateway retried
    assert dial(client, "1*1").text.startswith("CON Black soldier fly")


def test_out_of_order_callback_restarts(client):
    dial(client)
    r = dial(client, "1*1*1*1")
    assert r.text.startswith("CON ") and "Reset" in r.text


def test_another_phone_cannot_use_my_session(client):
    dial(client, session="SHARED")
    r = dial(client, "1", session="SHARED", phone="+254700000001")
    assert "xpired" in r.text


def test_session_store_basics():
    now = [0.0]
    s = SessionStore(ttl=10, max_sessions=3, clock=lambda: now[0])
    for i in range(5):
        s.put(UssdSession(id=str(i), owner="o"))
        now[0] += 1
    assert len(s) == 3 and s.get("0") is None and s.get("4") is not None
    now[0] += 20
    assert s.get("4") is None and s.get("3") is None


# ---------- AI behaviour ----------
def test_guidance_is_cached_between_callers(client, model):
    walk(client, 1, 1, 1, session="A")
    walk(client, 1, 1, 1, session="B", )
    assert len(model) == 1


def test_model_failure_gives_an_honest_message_and_back_still_works(client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("bedrock down")
    monkeypatch.setattr(bedrock_integration, "call_bedrock", boom)
    body = walk(client, 1, 1, 1)
    assert body.startswith("CON ") and "not available right now" in body
    assert dial(client, "1*1*1*0").text.startswith("CON Black soldier fly")


def test_slow_model_times_out_then_retry_uses_the_finished_answer(app_client, monkeypatch):
    def slow(content, system_text="", max_tokens=1600):
        time.sleep(0.4)
        return ModelText("Use clean water and shade.")
    monkeypatch.setattr(bedrock_integration, "call_bedrock", slow)
    monkeypatch.setattr(config, "USSD_AI_TIMEOUT_SECONDS", 0.1)
    with TestClient(app_client.app) as client:  # one event loop for the whole test, as in a running server
        assert "not available right now" in walk(client, 1, 1, 1, session="T1")
        time.sleep(0.6)
        assert "clean water" in walk(client, 1, 1, 1, session="T2")


def test_doses_are_withheld_and_markdown_removed(client, monkeypatch):
    monkeypatch.setattr(bedrock_integration, "call_bedrock",
                        lambda *a, **k: ModelText("# Tips\n- Apply 50 kg of DAP fertiliser per acre.\n- **Keep** it dry."))
    body = walk(client, 1, 3, 1)
    assert "50 kg" not in body and "DAP" not in body and "#" not in body and "*" not in body
    assert "Application rate withheld" in body
    assert "Keep it dry" in dial(client, "1*3*1*1").text


def test_prompt_contains_only_menu_fixed_text(client, model):
    walk(client, 1, 1, 2)
    assert model and "black soldier fly larvae" in model[0] and "9" not in model[0]


# ---------- protection ----------
def test_disabled_endpoint_is_not_found(client, monkeypatch):
    monkeypatch.setattr(config, "USSD_ENABLED", False)
    assert dial(client).status_code == 404


def test_callback_secret_is_required_when_set(client, monkeypatch):
    monkeypatch.setattr(config, "USSD_CALLBACK_SECRET", "s3cret-token")
    assert dial(client).status_code == 403
    assert client.post("/api/ussd?token=wrong", data={"sessionId": "a", "serviceCode": "*1#", "phoneNumber": PHONE, "text": ""}).status_code == 403
    ok = client.post("/api/ussd?token=s3cret-token", data={"sessionId": "a", "serviceCode": "*1#", "phoneNumber": PHONE, "text": ""})
    assert ok.status_code == 200 and ok.text == MAIN


def test_service_code_and_ip_allow_list(client, monkeypatch):
    monkeypatch.setattr(config, "USSD_SERVICE_CODE", "*384*1#")
    assert dial(client).text == MAIN
    assert dial(client, code="*999#").text.startswith("END ")
    monkeypatch.setattr(config, "USSD_ALLOWED_IPS", ["203.0.113.9"])
    assert dial(client).status_code == 403


def test_rate_limit_per_phone(client, monkeypatch):
    limiter.enabled = True
    try:
        monkeypatch.setattr(config, "USSD_LIMIT_PHONE_PER_MIN", 3)
        results = [dial(client, "", session=f"R{i}").text for i in range(5)]
        assert results[:3] == [MAIN] * 3 and results[3].startswith("END Too many")
        assert dial(client, "", session="R9", phone="+254799999999").text == MAIN  # another farmer is not affected
    finally:
        limiter.enabled = False
        limiter.reset()


def test_ai_limit_stops_model_calls(client, model, monkeypatch):
    limiter.enabled = True
    try:
        monkeypatch.setattr(config, "USSD_AI_LIMIT_PHONE_PER_MIN", 1)
        assert "larvae" in walk(client, 1, 1, 1, session="L1")
        assert "limit" in walk(client, 1, 1, 2, session="L2")
    finally:
        limiter.enabled = False
        limiter.reset()


def test_errors_are_graceful_and_do_not_log_the_phone(client, monkeypatch, caplog):
    def broken(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(ussd_api, "step", broken)
    dial(client)
    with caplog.at_level(logging.ERROR, logger="proteinai"):
        r = dial(client, "1")
    assert r.status_code == 200 and r.text == "END Service error. Please try again later."
    assert PHONE not in caplog.text and "254712345678" not in caplog.text and "ATUid_1" in caplog.text


def test_oversized_body_is_refused(client):
    r = client.post("/api/ussd", data={"sessionId": "a", "serviceCode": "*1#", "phoneNumber": PHONE, "text": "", "pad": "x" * 6000})
    assert r.text == "END Invalid request."


def test_existing_web_endpoints_are_unchanged(client):
    assert client.get("/api/v1/regions?country=KE").status_code == 200
    assert client.post("/api/farmer-guidance", data={"question": "x"}).status_code in (400, 422)
