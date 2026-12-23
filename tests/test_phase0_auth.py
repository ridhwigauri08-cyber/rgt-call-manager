"""Phase 0 ke fail-closed behaviour ke tests.

Ye tests wahi cheez check karte hain jo pehle audit me Critical nikli thi:
  - WEBHOOK_TOKEN set na ho to Vobiz webhook 503 (pehle khula tha)
  - SYNC_SECRET set na ho to /sync/* 503 (pehle khula tha)
  - ADMIN_PASSWORD set na ho to app boot hi na kare (pehle 'rgt@2026' chal jaata tha)

Chalane ka tarika:  python -m pytest tests/test_phase0_auth.py -q
"""
from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient

from app import config
from app.config import settings
from app.main import app


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_webhook_fails_closed_without_token(client, monkeypatch):
    monkeypatch.setattr(settings, "webhook_token", "")
    response = client.post("/vobiz/answer", data={"CallUUID": "p0-1", "From": "9999900011"})
    assert response.status_code == 503
    assert "WEBHOOK_TOKEN" in response.text


def test_webhook_rejects_wrong_token(client, monkeypatch):
    monkeypatch.setattr(settings, "webhook_token", "the-right-token")
    response = client.post("/vobiz/answer?token=galat",
                           data={"CallUUID": "p0-2", "From": "9999900012"})
    assert response.status_code == 403


def test_webhook_accepts_right_token(client, monkeypatch):
    monkeypatch.setattr(settings, "webhook_token", "the-right-token")
    response = client.post("/vobiz/answer?token=the-right-token",
                           data={"CallUUID": "p0-3", "From": "9999900013"})
    assert response.status_code == 200


def test_sync_fails_closed_without_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "sync_secret", "")
    monkeypatch.setattr(settings, "khatabook_keys", [])
    response = client.post("/sync/enquiry",
                           json={"source": "kisan_app", "phone": "9999900014",
                                 "query": "rate kya hai"})
    assert response.status_code == 503
    assert "SYNC_SECRET" in response.text


def test_admin_password_is_required(monkeypatch):
    """ADMIN_PASSWORD khaali ho to config_errors me dikhe (app boot par crash nahi)."""
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    built = config.Settings()
    assert any("ADMIN_PASSWORD" in e for e in built.config_errors)


def test_admin_password_rejects_old_default(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "rgt@2026")
    built = config.Settings()
    assert any("rgt@2026" in e for e in built.config_errors)


def test_admin_password_accepts_strong_value(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "ek-lamba-naya-password-2026")
    built = config.Settings()
    assert built.admin_password == "ek-lamba-naya-password-2026"


def test_login_blocks_when_admin_password_missing(client, monkeypatch):
    """Config adhuri ho to login 503 — par app chalta rahe aur health me wajah dikhe."""
    from app.config import settings

    monkeypatch.setattr(settings, "config_errors", ["ADMIN_PASSWORD set nahi hai"])
    response = client.post("/login", data={"username": "admin", "password": "x"})
    assert response.status_code == 503

    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["config_ok"] is False
    assert any("ADMIN_PASSWORD" in e for e in body["config_errors"])
