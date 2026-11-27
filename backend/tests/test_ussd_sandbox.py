"""Simulated Africa's Talking sandbox callbacks. Requests look like the gateway's: a form POST to the callback URL with
?token=, the fields sessionId, serviceCode, phoneNumber, networkCode and text, and `text` holding the whole path joined by "*".
Nothing here touches the network: sockets are blocked, Bedrock is mocked, and no SMS code exists."""
import logging
import socket
import pytest
from fastapi.testclient import TestClient
from backend.api import ussd as ussd_api
from backend.core import config
from backend.domains.ussd import guidance
from backend.integrations import bedrock as bedrock_integration
from backend.integrations.bedrock import ModelText

TOKEN = "sandbox-test-token"
CODE = "*384*1234#"
PHONE = "+254711000222"
CALLBACK = f"/api/ussd?token={TOKEN}"
MAIN_MENU = (
    "CON PROTEINAI FARMER SERVICES\n1. Crop guidance\n2. Market prices\n3. Production costs\n"
    "4. Farm progress\n5. Greenhouse advice\n6. Harvest and storage\n0. Exit"
)


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("A USSD test tried to open a network connection.")
    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(config, "USSD_ENABLED", True)
    monkeypatch.setattr(config, "USSD_CALLBACK_SECRET", TOKEN)
    monkeypatch.setattr(config, "USSD_SERVICE_CODE", CODE)
    monkeypatch.setattr(config, "USSD_ALLOWED_IPS", [])
    monkeypatch.setattr(bedrock_integration, "call_bedrock",
                        lambda *a, **k: ModelText("Start with healthy stock. Keep the area clean and shaded. Check it every day."))
    ussd_api.store.clear()
    guidance.clear()
    yield
    ussd_api.store.clear()
    guidance.clear()


@pytest.fixture
def gateway(app_client):
    http = TestClient(app_client.app)

    def callback(text="", session="ATUid_sandbox001", phone=PHONE):
        return http.post(CALLBACK, data={
            "sessionId": session, "serviceCode": CODE, "phoneNumber": phone, "networkCode": "99999", "text": text,
        })
    return callback


def assert_valid_ussd(response):
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert response.text.startswith(("CON ", "END "))
    assert len(response.text) <= config.USSD_MAX_CHARS


def test_initial_menu(gateway):
    r = gateway("")
    assert_valid_ussd(r)
    assert r.text == MAIN_MENU


def test_select_crop_guidance(gateway):
    gateway("")
    r = gateway("1")
    assert_valid_ussd(r)
    assert r.text == "CON Crop guidance\n1. Black soldier fly\n2. Mealworms\n3. Soybean\n4. Mushrooms\n5. Spirulina\n0. Back"


def test_select_market_prices_makes_nothing_up(gateway):
    gateway("")
    r = gateway("2")
    assert_valid_ussd(r)
    assert r.text.startswith("CON Market prices have not been provided yet.")
    assert "KES" not in r.text and "Ksh" not in r.text and not any(c.isdigit() for c in r.text.replace("0. Back", "").replace("00. Menu", ""))


def test_invalid_selection_repeats_the_menu(gateway):
    gateway("")
    r = gateway("9")
    assert_valid_ussd(r)
    assert r.text.startswith("CON Invalid") and "PROTEINAI FARMER SERVICES" in r.text
    assert gateway("9*2").text.startswith("CON Market prices")  # the session carries on after a mistake


def test_exit_ends_the_session(gateway):
    gateway("")
    r = gateway("0")
    assert_valid_ussd(r)
    assert r.text == "END Thank you for using ProteinAI. Goodbye."
    assert len(ussd_api.store) == 0


def test_several_interactions_in_one_session(gateway):
    steps = [
        ("", "CON PROTEINAI FARMER SERVICES"),
        ("1", "CON Crop guidance"),
        ("1*3", "CON Soybean\n1. Getting started"),
        ("1*3*1", "CON 1/2 Start with healthy stock."),
        ("1*3*1*0", "CON Soybean\n1. Getting started"),
        ("1*3*1*0*0", "CON Crop guidance"),
        ("1*3*1*0*0*0", "CON PROTEINAI FARMER SERVICES"),
        ("1*3*1*0*0*0*2", "CON Market prices"),
        ("1*3*1*0*0*0*2*00", "CON PROTEINAI FARMER SERVICES"),
        ("1*3*1*0*0*0*2*00*0", "END "),
    ]
    for text, expected in steps:
        r = gateway(text)
        assert_valid_ussd(r)
        assert r.text.startswith(expected), (text, r.text)
    assert len(ussd_api.store) == 0


def test_two_phones_use_separate_sessions_at_once(gateway):
    gateway("", session="ATUid_A", phone="+254711000001")
    gateway("", session="ATUid_B", phone="+254711000002")
    assert gateway("1", session="ATUid_A", phone="+254711000001").text.startswith("CON Crop guidance")
    assert gateway("2", session="ATUid_B", phone="+254711000002").text.startswith("CON Market prices")
    assert gateway("1*1", session="ATUid_A", phone="+254711000001").text.startswith("CON Black soldier fly")


def test_the_callback_needs_the_token(app_client):
    http = TestClient(app_client.app)
    fields = {"sessionId": "ATUid_x", "serviceCode": CODE, "phoneNumber": PHONE, "text": ""}
    assert http.post("/api/ussd", data=fields).status_code == 403
    assert http.post("/api/ussd?token=nope", data=fields).status_code == 403


def test_a_get_request_is_not_a_callback(app_client):
    assert TestClient(app_client.app).get(CALLBACK).status_code == 405


# ---------- logging ----------
def test_logs_show_session_and_status_but_not_the_phone_or_input(gateway, caplog):
    with caplog.at_level(logging.INFO, logger="proteinai"):
        gateway("", session="ATUid_log1")
        gateway("1", session="ATUid_log1")
        gateway("1*9", session="ATUid_log1")
        gateway("9", session="ATUid_unknown")
    text = caplog.text
    assert "session=ATUid_log1 step=0 status=new reply=CON" in text
    assert "session=ATUid_log1 step=1 status=ok reply=CON" in text
    assert "session=ATUid_unknown step=1 status=expired" in text
    assert PHONE not in text and "711000222" not in text and TOKEN not in text


def test_rejected_requests_are_logged_without_echoing_the_input(app_client, caplog):
    http = TestClient(app_client.app)
    with caplog.at_level(logging.INFO, logger="proteinai"):
        http.post(CALLBACK, data={"sessionId": "<script>", "serviceCode": CODE, "phoneNumber": PHONE, "text": ""})
    assert "status=rejected_invalid_fields" in caplog.text and "<script>" not in caplog.text


def test_access_log_hides_the_token():
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                               ("127.0.0.1:1", "POST", f"/api/ussd?token={TOKEN}&x=1", "1.1", 200), None)
    assert ussd_api._RedactToken().filter(record)
    assert TOKEN not in record.getMessage() and "token=[hidden]&x=1" in record.getMessage()


def test_several_service_codes_can_share_one_callback(app_client, monkeypatch):
    monkeypatch.setattr(config, "USSD_SERVICE_CODE", "*384*1234#, *483*5678#")
    http = TestClient(app_client.app)

    def call(code):
        return http.post(CALLBACK, data={"sessionId": "ATUid_multi", "serviceCode": code, "phoneNumber": PHONE, "text": ""}).text
    assert call("*384*1234#") == MAIN_MENU
    assert call("*483*5678#") == MAIN_MENU
    assert call("*483*9999#").startswith("END This service is not available")
