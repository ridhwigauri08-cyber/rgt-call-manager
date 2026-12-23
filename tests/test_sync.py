"""Tests for real-time sync: enquiry ingest, answer engine, outbox, caller origin."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app import db, kb, outbound, sync
from app.config import settings
from app.main import app


@pytest.fixture()
def client():
    db.init_db()
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient) -> TestClient:
    client.post("/login", data={"username": "admin", "password": "test123"},
                follow_redirects=False)
    return client


SYNC_SECRET = "test-sync-secret"


def _post(client, path, payload, auth=True):
    headers = {"Content-Type": "application/json"}
    if auth:  # Phase 0: sync endpoints fail-closed hain
        headers["X-Sync-Token"] = SYNC_SECRET
    return client.post(path, content=json.dumps(payload), headers=headers)


def test_enquiry_answered_from_admin_catalog(client):
    kb.save_entry("admin_app", "Plot 40x60 ka rate", "40x60 plot ka rate ₹1,850 per sqft hai",
                  "price", "plot, rate", priority=5)
    response = _post(client, "/sync/enquiry", {
        "source": "kisan_app", "external_id": "KIS-1001", "phone": "9111100011",
        "name": "Ramesh", "query": "plot 40x60 ka rate kitna hai",
    })
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "answered"
    assert "1,850" in data["answer"]
    assert data["answer_source"] == "admin_app"
    enquiry = db.q1("SELECT * FROM enquiries WHERE external_id = 'KIS-1001'")
    assert enquiry["status"] == "answered"
    assert enquiry["answered_by"] == "auto"


def test_unknown_enquiry_stays_open_then_shubh_answers(client):
    response = _post(client, "/sync/enquiry", {
        "source": "kisan_app", "external_id": "KIS-2002", "phone": "9222200022",
        "name": "Suresh", "query": "naya plot kab launch hoga warehouse ke paas",
    })
    data = response.json()
    assert data["status"] == "open"
    assert data["answer"] == ""
    enquiry_id = data["enquiry_id"]

    # Shubh jawab likhta hai
    result = sync.set_answer(enquiry_id, "Naya plot agle mahine launch hoga, aapko call karenge.",
                             by="shubh", create_kb_entry=True)
    assert result["kb_entry_id"]
    assert result["plan_item_id"]

    enquiry = db.q1("SELECT * FROM enquiries WHERE id = ?", (enquiry_id,))
    assert enquiry["status"] == "answered"
    assert enquiry["answered_by"] == "shubh"
    entry = db.q1("SELECT * FROM kb_entries WHERE id = ?", (result["kb_entry_id"],))
    assert "agle mahine" in entry["answer"]
    item = db.q1("SELECT * FROM plan_items WHERE id = ?", (result["plan_item_id"],))
    assert "agle mahine" in item["answer_text"]
    outbox = db.q("SELECT * FROM outbox WHERE status = 'pending'")
    assert any(row["event"] == "query_answered" for row in outbox)


def test_duplicate_enquiry_is_ignored(client):
    payload = {"source": "admin_app", "external_id": "ADM-777", "phone": "9333300033",
               "query": "registry kab hogi"}
    first = _post(client, "/sync/enquiry", payload).json()
    second = _post(client, "/sync/enquiry", payload).json()
    assert first["status"] in {"open", "answered"}
    assert second["status"] == "duplicate"
    count = db.q1("SELECT COUNT(*) AS n FROM enquiries WHERE external_id = 'ADM-777'")
    assert count["n"] == 1


def test_ledger_and_catalog_sync(client):
    ledger = _post(client, "/sync/ledger", {"rows": [
        {"name": "Mohan", "phone": "9444400044", "balance": "7,500"},
    ]}).json()
    assert ledger["written"] == 1
    customer = db.get_customer("9444400044")
    assert customer["outstanding"] == 7500.0
    assert customer["source"] == "khatabook"

    catalog = _post(client, "/sync/catalog", {"rows": [
        {"product": "50x80 corner", "rate": "2100", "availability": "2 plots available"},
    ]}).json()
    assert catalog["written"] == 1
    entry = db.q1("SELECT * FROM kb_entries WHERE tags LIKE '%50x80 corner%'")
    assert entry and "2100" in entry["answer"]


def test_payment_query_answers_from_khatabook(client):
    db.upsert_customer("9555500055", name="Kamla", source="khatabook", outstanding=4200)
    response = _post(client, "/sync/enquiry", {
        "source": "kisan_app", "external_id": "KIS-3003", "phone": "9555500055",
        "query": "mera payment kitna pending hai",
    }).json()
    assert response["status"] == "answered"
    assert response["answer_source"] == "khatabook"
    assert "4,200" in response["answer"]


def test_sync_signature_guard(client, monkeypatch):
    monkeypatch.setattr(settings, "sync_secret", "sync-secret-123")
    payload = {"source": "kisan_app", "external_id": "SIG-1", "phone": "9666600066",
               "query": "rate kya hai"}
    denied = _post(client, "/sync/enquiry", payload, auth=False)
    assert denied.status_code == 401
    allowed = client.post("/sync/enquiry?token=sync-secret-123", content=json.dumps(payload),
                          headers={"Content-Type": "application/json"})
    assert allowed.status_code == 200
    monkeypatch.setattr(settings, "sync_secret", "")


def test_outbox_flush_pushes_to_connector(client, monkeypatch):
    sync.save_connector("admin_app", "https://admin.example.com", "tok-1")
    sync.queue_outbox("admin_app", "query_answered", {"enquiry_id": 999, "answer": "test"})
    posted = {}

    def fake_post(url, payload, token=""):
        posted["url"] = url
        posted["payload"] = payload

    monkeypatch.setattr(sync, "_post", fake_post)
    result = sync.flush_outbox()
    assert result["sent"] >= 1
    assert posted["url"] == "https://admin.example.com/sync/event"
    assert posted["payload"]["event"] == "query_answered"


def test_origin_forwarded_vs_direct(client):
    db.upsert_customer("9777700077", name="Forwarded Caller")
    db.ex(
        "INSERT INTO calls (call_uuid, direction, from_number, to_number, status, "
        "query_type, started_at, notes, created_at) VALUES ('f-1','inbound','919777700077',"
        "'918310433838','missed','price',?,?,?)",
        (db.now_iso(), "plot ka rate kitna hai", db.now_iso()),
    )
    db.upsert_customer("9888800088", name="Direct Caller")
    db.ex(
        "INSERT INTO calls (call_uuid, direction, from_number, to_number, status, "
        "query_type, started_at, notes, created_at) VALUES ('d-1','inbound','919888800088',"
        "'919876543210','missed','price',?,?,?)",
        (db.now_iso(), "plot ka rate kitna hai", db.now_iso()),
    )
    outbound.generate()
    forwarded = db.q1("SELECT origin FROM plan_items WHERE phone = '919777700077'")
    direct = db.q1("SELECT origin FROM plan_items WHERE phone = '919888800088'")
    assert forwarded["origin"] == "forwarded"
    assert direct["origin"] == "direct"


def test_enquiries_page_renders(client):
    login(client)
    page = client.get("/enquiries")
    assert page.status_code == 200
    assert "Enquiry inbox" in page.text
    settings_page = client.get("/settings")
    assert settings_page.status_code == 200
    assert "/sync/enquiry" in settings_page.text


# ---------------------------------------------------------------- v2: real apps

def test_enquiry_accepts_kisan_query_shape(client):
    """Kisan/Admin lambda ka query object (queryId, mobile, callerName, question)."""
    kb.save_entry("admin_app", "Registry process", "Registry 15 din me ho jati hai",
                  "documents", "registry")
    response = _post(client, "/sync/enquiry", {
        "source": "admin_app",
        "queryId": "3f1a-query-1",
        "mobile": "9822011122",
        "callerName": "Rakesh",
        "question": "registry kab tak ho jayegi",
        "intent": "DOCUMENT",
        "needsFollowUp": True,
        "callId": "sarvam-abc",
    }).json()
    assert response["status"] == "answered"
    assert response["query_type"] == "documents"
    row = db.q1("SELECT * FROM enquiries WHERE external_id = '3f1a-query-1'")
    assert row["name"] == "Rakesh"
    assert row["call_id"] == "sarvam-abc"
    assert row["intent"] == "DOCUMENT"


def test_ledger_accepts_khatabook_entity_shape(client):
    """Khatabook ka {entity, data} payload."""
    result = _post(client, "/sync/ledger", {
        "entity": "account",
        "data": {"id": "acc-1", "type": "KISAAN", "name": "Ramesh Yadav",
                 "mobile": "9811100099", "balance": "15250.50"},
    }).json()
    assert result["written"] == 1
    customer = db.get_customer("9811100099")
    assert customer["name"] == "Ramesh Yadav"
    assert customer["outstanding"] == 15250.5


def test_sarvam_webhook_records_call_and_enquiry(client):
    payload = {
        "app_id": "rgt-voice",
        "interaction_id": "int-9f8e7d",
        "user_phone_number": "+919733334444",
        "duration": 142,
        "interaction_transcript": [
            {"role": "agent", "indic_text": "नमस्ते, बताइए क्या जानकारी चाहिए"},
            {"role": "user", "indic_text": "plot ka rate kitna hai aur registry kab hogi"},
        ],
        "final_agent_variables": {
            "query_id": "Q-778",
            "query": "plot ka rate kitna hai aur registry kab hogi",
            "caller_name": "Sohan",
            "intent": "RATE",
        },
        "recording_url": "https://sarvam.example.com/rec-9f8e7d.mp3",
    }
    first = _post(client, "/voice/sarvam", payload).json()
    assert first["status"] == "recorded"
    assert first["query_type"] == "price"

    call = db.call_by_uuid("sarvam-int-9f8e7d")
    assert call is not None
    assert call["from_number"] == "919733334444"
    assert call["duration"] == 142
    assert call["recording_url"].endswith(".mp3")
    assert "plot ka rate" in call["transcript"]

    enquiry = db.q1("SELECT * FROM enquiries WHERE external_id = 'Q-778'")
    assert enquiry["phone"] == "919733334444"
    assert enquiry["call_id"] == "sarvam-int-9f8e7d"

    second = _post(client, "/voice/sarvam", payload).json()
    assert second["status"] == "duplicate"
    count = db.q1("SELECT COUNT(*) AS n FROM calls WHERE call_uuid = 'sarvam-int-9f8e7d'")
    assert count["n"] == 1


def test_sync_event_receiver(client):
    response = _post(client, "/sync/event", {
        "from": "admin_app", "event": "query_answered",
        "payload": {"enquiry_id": 5, "answer": "ho gaya"},
    })
    assert response.status_code == 200
    assert response.json()["stored"] is True


def test_khatabook_header_auth(client, monkeypatch):
    """Khatabook bridge x-khatabook-key header bhejta hai — wahi chale."""
    monkeypatch.setattr(settings, "khatabook_keys", ["kb-key-1", "kb-key-2"])
    payload = {"entity": "account",
               "data": {"name": "Header Test", "mobile": "9844400011", "balance": "900"}}
    denied = _post(client, "/sync/ledger", payload, auth=False)
    assert denied.status_code == 401

    ok1 = client.post("/sync/ledger", content=json.dumps(payload),
                      headers={"Content-Type": "application/json",
                               "x-khatabook-key": "kb-key-1"})
    assert ok1.status_code == 200 and ok1.json()["written"] == 1

    ok2 = client.post("/sync/ledger", content=json.dumps(payload),
                      headers={"Content-Type": "application/json",
                               "x-khatabook-key": "kb-key-2"})
    assert ok2.status_code == 200

    # enquiry endpoint bhi wahi header leta hai
    ok3 = client.post("/sync/enquiry",
                      content=json.dumps({"queryId": "KB-1", "mobile": "9844400022",
                                          "question": "rate kya hai"}),
                      headers={"Content-Type": "application/json",
                               "x-khatabook-key": "kb-key-1"})
    assert ok3.status_code == 200
    monkeypatch.setattr(settings, "khatabook_keys", [])
