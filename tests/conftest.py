"""Test setup: Postgres par app chalata hai.

- CI me `DATABASE_URL` set hota hai (GitHub Actions ka postgres service) to wahi use hota hai.
- Local par kuch set nahi hota to embedded Postgres (pgserver) uth jata hai.
"""
import os
import tempfile

_pg_uri = os.environ.get("DATABASE_URL") or ""

if not _pg_uri:
    import pgserver

    _SERVER = pgserver.get_server(tempfile.mkdtemp(prefix="rgt-pg-"), cleanup_mode=None)
    _pg_uri = _SERVER.get_uri()

os.environ["DATABASE_URL"] = _pg_uri
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="rgt-test-"))
os.environ.setdefault("SESSION_SECRET", "test-secret-key")
os.environ.setdefault("ADMIN_USER", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test123")
os.environ.setdefault("AGENT_NUMBERS", "919876543210")
os.environ.setdefault("MAIN_ENQUIRY_NUMBER", "8310433838")
os.environ.setdefault("APP_BASE_URL", "https://calls.example.com")
os.environ.setdefault("WEBHOOK_TOKEN", "")
os.environ.setdefault("SYNC_SECRET", "")
