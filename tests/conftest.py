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
# Force — CI/runner ka env test ko affect na kare
os.environ["SESSION_SECRET"] = "test-secret-key"
os.environ["ADMIN_USER"] = "admin"
os.environ["ADMIN_PASSWORD"] = "test123"
os.environ["AGENT_NUMBERS"] = "919876543210"
os.environ["AGENT_DIRECT_NUMBER"] = "08064269488"
os.environ["MAIN_ENQUIRY_NUMBER"] = "8310433838"
os.environ["APP_BASE_URL"] = "https://calls.example.com"
# Phase 0: webhook/sync fail-closed hain, isliye tests ko asli values chahiye
os.environ["WEBHOOK_TOKEN"] = "test-webhook-token"
os.environ["SYNC_SECRET"] = "test-sync-secret"
os.environ["KHATABOOK_KEYS"] = ""
os.environ["VOICE_WEBHOOK_SECRET"] = ""
