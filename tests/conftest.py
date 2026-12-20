"""Test setup: ek real Postgres (embedded pgserver) par app chalata hai.

Isliye jo SQL production me Neon par chalega, wahi test me chalta hai.
"""
import os
import tempfile

import pgserver

_PG_DIR = tempfile.mkdtemp(prefix="rgt-pg-")
_SERVER = pgserver.get_server(_PG_DIR, cleanup_mode=None)

os.environ["DATABASE_URL"] = _SERVER.get_uri()
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="rgt-test-")
os.environ["SESSION_SECRET"] = "test-secret-key"
os.environ["ADMIN_USER"] = "admin"
os.environ["ADMIN_PASSWORD"] = "test123"
os.environ["AGENT_NUMBERS"] = "919876543210"
os.environ["MAIN_ENQUIRY_NUMBER"] = "8310433838"
os.environ["APP_BASE_URL"] = "https://calls.example.com"
os.environ["WEBHOOK_TOKEN"] = ""
os.environ["SYNC_SECRET"] = ""
