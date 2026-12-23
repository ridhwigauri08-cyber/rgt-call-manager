"""Phase 2C — Call Manager ke Medium findings ke tests.

C1  instruction endpoints bina auth 401, session ke saath 200
C2  SQLite par placeholder translate nahi hota (`?` hi rehta hai)
C3  ledger sync me payment/entry se outstanding nahi badalta
C4  'aaj ki calls' UTC din se ginti hai
C5  Vobiz par transient 5xx/timeout par retry hota hai
C6  requirements me pypdf hai
C7  schema me naya user executive banta hai (admin nahi)

Chalane ka tarika:  python -m pytest tests/test_phase2c.py -q
"""
from __future__ import annotations

import pathlib

import pytest
from fastapi.testclient import TestClient

from app import db, sync, vobiz
from app.config import settings
from app.main import app

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture()
def client():
    db.init_db()
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient) -> TestClient:
    client.post("/login", data={"username": "admin", "password": "test123"},
                follow_redirects=False)
    return client


def test_instruction_endpoints_need_auth(client):
    # bina cookie / bina token
    r = client.get("/api/mcp/live/1/instruction")
    assert r.status_code == 401, r.text
    r = client.get("/api/mcp/agent/instruction", params={"call_id": 1})
    assert r.status_code == 401, r.text

    # session ke saath
    login(client)
    r = client.get("/api/mcp/live/1/instruction")
    assert r.status_code == 200, r.text
    r = client.get("/api/mcp/agent/instruction", params={"call_id": 1})
    assert r.status_code == 200, r.text


def test_instruction_endpoints_service_token(client):
    token = settings.sync_secret or "test-sync-secret"
    r = client.get("/api/mcp/live/1/instruction", params={"token": token})
    assert r.status_code == 200, r.text


def test_sqlite_placeholder_untouched(monkeypatch):
    monkeypatch.setattr(db, "_USE_PG", False)
    assert db._sql("select * from calls where id = ?") == "select * from calls where id = ?"
    monkeypatch.setattr(db, "_USE_PG", True)
    assert db._sql("select * from calls where id = ?") == "select * from calls where id = %s"


def test_ledger_payment_does_not_set_outstanding(client):
    phone = "919800011122"
    db.ex("DELETE FROM customers WHERE phone = ?", (phone,))
    db.ex("DELETE FROM ledger WHERE phone = ?", (phone,))

    # pehle account row se asli bakaya
    sync.ingest_ledger({"entity": "account",
                        "data": {"name": "Test Kisan", "mobile": phone, "balance": 5000}})
    row = db.q1("SELECT outstanding FROM customers WHERE phone = ?", (phone,))
    assert float(row["outstanding"]) == 5000.0

    # ab ek payment — isse outstanding nahi badalna chahiye
    sync.ingest_ledger({"entity": "payment",
                        "data": {"name": "Test Kisan", "mobile": phone, "amount": 500}})
    row = db.q1("SELECT outstanding FROM customers WHERE phone = ?", (phone,))
    assert float(row["outstanding"]) == 5000.0, row


def test_today_count_uses_utc(client):
    db.ex("DELETE FROM calls WHERE call_uuid = ?", ("utc-test-1",))
    db.ex(
        "INSERT INTO calls (call_uuid, direction, status, started_at, created_at) "
        "VALUES (?, 'inbound', 'answered', ?, ?)",
        ("utc-test-1", db.now_iso(), db.now_iso()),
    )
    stats = db.call_stats(1)
    assert stats["today"] >= 1, stats
    db.ex("DELETE FROM calls WHERE call_uuid = ?", ("utc-test-1",))


def test_vobiz_retries_transient_errors(monkeypatch):
    calls = {"n": 0}

    class FakeResp:
        def __init__(self, code):
            self.status_code = code
            self.text = "boom"
            self.headers = {}

        def json(self):
            return {"ok": True}

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, *a, **k):
            calls["n"] += 1
            return FakeResp(500 if calls["n"] < 3 else 200)

    monkeypatch.setattr(vobiz.httpx, "Client", FakeClient)
    monkeypatch.setattr(vobiz.time, "sleep", lambda *_: None)
    # credentials test me nahi hain — sirf retry logic dekhna hai
    monkeypatch.setattr(type(settings), "vobiz_configured", property(lambda self: True))
    out = vobiz._post("/v1/Call/", {"x": 1})
    assert calls["n"] == 3, calls
    assert out == {"ok": True}


def test_requirements_has_pypdf():
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "pypdf" in text


def test_schema_default_role_is_executive():
    text = (ROOT / "app" / "schema.sql").read_text(encoding="utf-8")
    assert "DEFAULT 'executive'" in text
