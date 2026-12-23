"""End-to-end tests: webhooks, auth, analysis, knowledge base and the plan."""
from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient

from app import analytics, db, kb, outbound, vobiz
from app.main import app

# Phase 0: /vobiz/* ab WEBHOOK_TOKEN maangta hai (fail-closed)
WEBHOOK = {"token": "test-webhook-token"}

INBOUND_FORM = {
    "CallUUID": "uuid-in-1",
    "From": "9876543210",
    "To": "8310433838",
    "Direction": "inbound",
    "CallStatus": "in-progress",
}


@pytest.fixture()
def client():
    db.init_db()
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient) -> TestClient:
    response = client.post("/login", data={"username": "admin", "password": "test123"},
                           follow_redirects=False)
    assert response.status_code == 303
    return client


def test_health_and_login_required(client):
    assert client.get("/api/health").json()["status"] == "ok"
    page = client.get("/", follow_redirects=False)
    assert page.status_code in (307, 303)
    assert page.headers["location"] == "/login"


def test_login_flow(client):
    assert client.post("/login", data={"username": "admin", "password": "wrong"},
                       follow_redirects=False).status_code == 200
    login(client)
    home = client.get("/")
    assert home.status_code == 200
    assert "Dashboard" in home.text


def test_inbound_answer_returns_vobiz_xml(client):
    response = client.post("/vobiz/answer", params=WEBHOOK, data=INBOUND_FORM)
    assert response.status_code == 200
    body = response.text
    assert body.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    assert "<Response>" in body
    assert "<Speak" in body
    assert "<Record" in body
    assert "<Dial" in body
    assert "919876543210" in body          # Shubh ka number dial hota hai
    assert 'callerId="918310433838"' in body
    assert "/vobiz/dial-action" in body
    assert "/vobiz/recording" in body

    call = db.call_by_uuid("uuid-in-1")
    assert call is not None
    assert call["direction"] == "inbound"
    assert call["from_number"] == "919876543210"
    assert call["status"] == "ringing"


def test_missed_call_creates_callback_plan_item(client):
    client.post("/vobiz/answer", params=WEBHOOK, data={**INBOUND_FORM, "CallUUID": "uuid-miss-1",
                                       "From": "9812345678"})
    action = client.post("/vobiz/dial-action", params=WEBHOOK, data={
        "CallUUID": "uuid-miss-1", "DialALegUUID": "uuid-miss-1",
        "DialBLegUUID": "", "DialHangupCause": "NO_ANSWER",
    })
    assert action.status_code == 200
    assert "wapas call karenge" in action.text
    call = db.call_by_uuid("uuid-miss-1")
    assert call["status"] == "missed"
    item = db.q1("SELECT * FROM plan_items WHERE phone = ?", ("919812345678",))
    assert item is not None
    assert item["status"] == "pending"


def test_answered_call_and_recording(client):
    client.post("/vobiz/answer", params=WEBHOOK, data={**INBOUND_FORM, "CallUUID": "uuid-ans-1",
                                       "From": "9700112233"})
    client.post("/vobiz/dial-action", params=WEBHOOK, data={
        "CallUUID": "uuid-ans-1", "DialBLegUUID": "bleg-1",
        "DialRingDuration": "12",
    })
    call = db.call_by_uuid("uuid-ans-1")
    assert call["status"] == "answered"
    assert call["answered_at"]

    client.post("/vobiz/recording", params=WEBHOOK, data={
        "call_uuid": "uuid-ans-1", "record_url": "https://cdn.vobiz.ai/rec-1.mp3",
        "recording_duration": "95", "recording_id": "rec-1",
    })
    call = db.call_by_uuid("uuid-ans-1")
    assert call["recording_url"] == "https://cdn.vobiz.ai/rec-1.mp3"

    client.post("/vobiz/hangup", params=WEBHOOK, data={
        "CallUUID": "uuid-ans-1", "Duration": "95", "HangupCause": "NORMAL_CLEARING",
    })
    call = db.call_by_uuid("uuid-ans-1")
    assert call["duration"] == 95
    assert call["status"] == "answered"
    assert call["summary"]


def test_classification_hindi_and_english():
    assert analytics.classify("plot ka rate kitna hai")[0] == "price"
    assert analytics.classify("registry aur kagaz ka process")[0] == "documents"
    assert analytics.classify("EMI ya loan option hai")[0] == "payment"
    assert analytics.classify("site visit karna hai address bhejo")[0] == "location"
    assert analytics.classify("")[0] == "general"


def test_kb_import_and_matching(client):
    csv_text = (
        "Question,Answer,Category,Tags\n"
        "50x80 plot ka rate,\"50x80 plot ₹2,100 per sqft\",price,\"rate,plot\"\n"
        "Registry kab hogi,Registry 15 din me ho jati hai,documents,registry\n"
    )
    report = kb.import_file(_write_temp(csv_text, ".csv"), "admin_app", "plots.csv")
    assert report["rows"] == 2
    assert report["kb_added"] == 2
    assert report["columns"]["question"] == "Question"
    hits = kb.match("50x80 plot ka rate kitna hai", "price")
    assert hits and "2,100" in hits[0]["answer"]


def test_khatabook_import_creates_customers(client):
    csv_text = (
        "Party Name,Mobile,Balance\n"
        "Suresh Kumar,9876500011,\"12,500\"\n"
        "Meena Devi,9876500022,8000\n"
    )
    report = kb.import_file(_write_temp(csv_text, ".csv"), "khatabook", "ledger.csv")
    assert report["customers"] == 2
    assert report["ledger"] == 2
    customer = db.get_customer("9876500011")
    assert customer["name"] == "Suresh Kumar"
    assert customer["outstanding"] == 12500.0


def test_plan_generation_and_click_to_call(client, monkeypatch):
    db.upsert_customer("9800011122", name="Test Caller")
    db.ex(
        "INSERT INTO calls (call_uuid, direction, from_number, to_number, status, "
        "query_type, started_at, notes, created_at) VALUES ('p-1','inbound','919800011122',"
        "'918310433838','missed','price',?,?,?)",
        (db.now_iso(), "plot ka rate kitna hai", db.now_iso()),
    )
    result = outbound.generate()
    assert result["created"] >= 1
    item = db.q1("SELECT * FROM plan_items WHERE phone = '919800011122'")
    assert item and item["status"] == "pending"
    assert "Test Caller" in item["script"]

    sent = {}

    def fake_make_call(**kwargs):
        sent.update(kwargs)
        return {"api_id": "api-1", "request_uuid": "uuid-out-1", "message": "Call fired"}

    monkeypatch.setattr(vobiz, "make_call", fake_make_call)
    outbound.call_now(item["id"])
    assert sent["to"] == "919876543210"           # agent pehle
    assert "plan_id=" in sent["answer_url"]
    call = db.call_by_uuid("uuid-out-1")
    assert call["direction"] == "outbound"
    assert db.q1("SELECT status FROM plan_items WHERE id = ?", (item["id"],))["status"] == "calling"


def test_outbound_answer_dials_customer(client):
    item_id = db.ex(
        "INSERT INTO plan_items (customer_id, phone, name, priority, reason, query_type, "
        "answer_text, script, status, created_at, updated_at) "
        "VALUES (1, '919812345678', 'Demo', 70, 'missed', 'price', 'rate 1850', 'script', "
        "'pending', ?, ?)",
        (db.now_iso(), db.now_iso()),
    )
    response = client.post(f"/vobiz/outbound-answer?plan_id={item_id}&token=test-webhook-token",
                           data={"CallUUID": "uuid-out-2"})
    assert response.status_code == 200
    assert "919812345678" in response.text
    assert "/vobiz/outbound-action" in response.text


def test_webhook_token_guard(client, monkeypatch):
    monkeypatch.setattr(vobiz.settings, "webhook_token", "s3cret")
    assert client.post("/vobiz/answer", params=WEBHOOK, data=INBOUND_FORM).status_code == 403
    ok = client.post("/vobiz/answer?token=s3cret",
                     data={**INBOUND_FORM, "CallUUID": "uuid-token-1"})
    assert ok.status_code == 200
    monkeypatch.setattr(vobiz.settings, "webhook_token", "")


def test_pages_render(client):
    login(client)
    for path in ["/", "/calls", "/plan", "/kb", "/summary", "/import", "/settings"]:
        response = client.get(path)
        assert response.status_code == 200, path
        assert "RGT" in response.text


def test_call_detail_and_update(client):
    client.post("/vobiz/answer", params=WEBHOOK, data={**INBOUND_FORM, "CallUUID": "uuid-detail-1",
                                       "From": "9555667788"})
    call = db.call_by_uuid("uuid-detail-1")
    login(client)
    page = client.get(f"/calls/{call['id']}")
    assert page.status_code == 200
    client.post(f"/calls/{call['id']}/update",
                data={"notes": "Registry aur documents poochhe", "disposition": "Interested",
                      "query_type": ""})
    call = db.call_by_uuid("uuid-detail-1")
    assert call["query_type"] == "documents"
    assert call["disposition"] == "Interested"


def _write_temp(text: str, suffix: str):
    import pathlib
    import tempfile

    handle = tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8")
    handle.write(text)
    handle.close()
    return pathlib.Path(handle.name)


def test_json_api_for_mobile(client):
    """Flutter app in JSON endpoints ko use karta hai."""
    client.post("/vobiz/answer", params=WEBHOOK, data={**INBOUND_FORM, "CallUUID": "uuid-api-1",
                                       "From": "9777700011"})
    login(client)

    calls = client.get("/api/calls?days=30").json()
    assert calls["count"] >= 1
    assert any(c["from"].endswith("00011") for c in calls["calls"])
    assert "query_label" in calls["calls"][0]

    plan = client.get("/api/plan").json()
    assert "items" in plan

    enq = client.post("/sync/enquiry",
                      json={"source": "kisan_app", "queryId": "API-1",
                            "mobile": "9777700022", "question": "rate kya hai"},
                      headers={"X-Sync-Token": "test-sync-secret"}).json()
    listing = client.get("/api/enquiries").json()
    assert listing["count"] >= 1

    if enq["status"] == "open":
        answered = client.post(f"/api/enquiries/{enq['enquiry_id']}/answer",
                               data={"answer": "Rate 1850 per sqft hai"}).json()
        assert answered["ok"] is True


def test_mobile_admin_apis(client):
    """Users, KB CRUD, enquiry detail, info aur reset — sab server par."""
    login(client)

    assert client.get("/api/me").json()["role"] == "admin"

    created = client.post("/api/users", data={"username": "sunita", "password": "secret123",
                                              "role": "executive"}).json()
    assert created["ok"] and created["username"] == "sunita"
    assert any(u["username"] == "sunita" for u in client.get("/api/users").json()["users"])

    upd = client.patch(f"/api/users/{created['id']}",
                       data={"password": "newsecret1", "role": "admin"}).json()
    assert upd["changed"] is True
    assert client.delete(f"/api/users/{created['id']}").json()["ok"] is True

    entry = client.post("/api/kb", data={"question": "40x60 rate?", "answer": "1850 per sqft",
                                         "category": "price", "tags": "plot"}).json()
    assert entry["ok"]
    assert client.patch(f"/api/kb/{entry['id']}", data={"answer": "1900 per sqft"}).json()["ok"]
    assert client.delete(f"/api/kb/{entry['id']}").json()["ok"] is True

    enq = client.post("/sync/enquiry", headers={"X-Sync-Token": "test-sync-secret"},
                      json={"source": "kisan_app", "queryId": "API-DETAIL",
                                             "mobile": "9777700033",
                                             "question": "plot ka rate kitna hai"}).json()
    detail = client.get(f"/api/enquiries/{enq['enquiry_id']}").json()
    assert detail["enquiry"]["id"] == enq["enquiry_id"]
    assert "customer" in detail and "calls" in detail

    info = client.get("/api/info").json()
    assert info["about"]["app"] == "RGT Call Manager"
    assert len(info["instructions"]) >= 5

    reset = client.post("/api/admin/reset", data={"confirm": "RESET"}).json()
    assert reset["ok"] is True
    assert "calls" in reset["deleted"]
