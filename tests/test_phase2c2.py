"""Phase 2C-2 — teen chhote security findings.

D1  upload size cap: limit se badi file par 413 (helper + /import route)
D2  log redaction: token/key/secret call_events me mask hokar jaate hain
D3  Neon support function: key check + CORS env + generic error (source level)

Chalane ka tarika:  python -m pytest tests/test_phase2c2.py -q
"""
from __future__ import annotations

import io
import pathlib

import pytest
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.uploads import MAX_DOC_BYTES, read_upload

ROOT = pathlib.Path(__file__).resolve().parent.parent


class FakeUpload(UploadFile):
    def __init__(self, data: bytes, name: str = "x.csv"):
        super().__init__(file=io.BytesIO(data), filename=name)
        self._data = data

    async def read(self, size: int = -1) -> bytes:
        return self._data[:size] if size and size > 0 else self._data


@pytest.mark.anyio
async def test_read_upload_rejects_oversize():
    with pytest.raises(HTTPException) as exc:
        await read_upload(FakeUpload(b"a" * (MAX_DOC_BYTES + 10)), limit=MAX_DOC_BYTES,
                          label="import file")
    assert exc.value.status_code == 413


@pytest.mark.anyio
async def test_read_upload_allows_small():
    data = await read_upload(FakeUpload(b"a,b\n1,2\n"), limit=MAX_DOC_BYTES)
    assert data == b"a,b\n1,2\n"


def test_import_route_rejects_big_file():
    db.init_db()
    with TestClient(app) as client:
        client.post("/login", data={"username": "admin", "password": "test123"},
                    follow_redirects=False)
        big = b"x" * (MAX_DOC_BYTES + 1024)
        r = client.post("/import", data={"source": "admin_app"},
                        files={"file": ("big.csv", big, "text/csv")},
                        follow_redirects=False)
        assert r.status_code == 413, r.status_code


def test_redact_masks_secrets():
    text = ("https://x/api?token=abc123&key=SECRET9&call_id=7&password=hunter2 "
            '{"api_key": "zzz"}')
    out = db.redact(text)
    assert "abc123" not in out and "SECRET9" not in out and "hunter2" not in out
    assert "call_id=7" in out


def test_add_event_stores_redacted_payload():
    db.init_db()
    db.add_event("redact-test-uuid", "webhook", "token=supersecret&call_id=42")
    row = db.q1("SELECT payload FROM call_events WHERE call_uuid = ?", ("redact-test-uuid",))
    assert row is not None
    assert "supersecret" not in row["payload"]
    assert "***" in row["payload"]
    assert "call_id=42" in row["payload"]
    db.ex("DELETE FROM call_events WHERE call_uuid = ?", ("redact-test-uuid",))


def test_neon_function_hardened():
    src = (ROOT / "neon-functions" / "answer-support-questions" / "index.ts").read_text(encoding="utf-8")
    assert "SUPPORT_KEY" in src, "key check nahi hai"
    assert "authOk(request)" in src
    assert "SUPPORT_CORS_ORIGIN" in src
    assert '"Access-Control-Allow-Origin": "*"' not in src, "CORS abhi bhi wildcard"
    assert "detail: String(error)" not in src, "DB error text abhi bhi client ko jaata hai"
