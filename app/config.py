"""Configuration for RGT Gola Gaddi Call Manager.

All values come from environment variables, with an optional .env file next to
the project root. Nothing here talks to the network; importing this module is
safe in tests.
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader (no external dependency)."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(BASE_DIR / ".env")


def _env(key: str, default: str = "") -> str:
    value = os.environ.get(key)
    return default if value is None or value.strip() == "" else value.strip()


def _bool(key: str, default: bool = False) -> bool:
    return _env(key, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def digits(value: str | None) -> str:
    """Normalise a phone number to digits with 91 country code.

    8310433838      -> 918310433838
    08310433838     -> 918310433838
    +91 83104 33838 -> 918310433838
    """
    d = "".join(ch for ch in (value or "") if ch.isdigit())
    if len(d) == 10:
        d = "91" + d
    elif len(d) == 11 and d.startswith("0"):
        d = "91" + d[1:]
    elif len(d) == 13 and d.startswith("091"):
        d = d[1:]
    return d


def fmt_phone(value: str | None) -> str:
    d = digits(value)
    if len(d) == 12 and d.startswith("91"):
        return f"+91 {d[2:7]} {d[7:]}"
    if d:
        return "+" + d
    return "—"


def _persisted_secret(data_dir: Path) -> str:
    """Session secret that survives restarts, created on first run."""
    data_dir.mkdir(parents=True, exist_ok=True)
    key_file = data_dir / "session.key"
    if key_file.exists():
        value = key_file.read_text(encoding="utf-8").strip()
        if value:
            return value
    value = secrets.token_hex(32)
    key_file.write_text(value, encoding="utf-8")
    try:
        key_file.chmod(0o600)
    except OSError:
        pass
    return value


class Settings:
    def __init__(self) -> None:
        self.app_name = _env("APP_NAME", "RGT Gola Gaddi · Call Manager")
        self.org_name = _env("ORG_NAME", "RGT Gola Gaddi")
        self.base_url = _env("APP_BASE_URL", "http://localhost:8000").rstrip("/")

        # Neon.tech Postgres (production). Khaali = local SQLite demo mode.
        self.database_url = _env("DATABASE_URL", "")
        self.db_pool_size = int(_env("DB_POOL_SIZE", "5"))
        self.data_dir = Path(_env("DATA_DIR", str(BASE_DIR / "data")))
        self.db_path = Path(_env("DB_PATH", str(self.data_dir / "rgt_calls.sqlite3")))

        # Vobiz account
        self.vobiz_auth_id = _env("VOBIZ_AUTH_ID")
        self.vobiz_auth_token = _env("VOBIZ_AUTH_TOKEN")
        self.vobiz_api_base = _env("VOBIZ_API_BASE", "https://api.vobiz.ai/api/v1").rstrip("/")
        self.vobiz_timeout = float(_env("VOBIZ_TIMEOUT", "20"))

        # Numbers
        self.main_number = digits(_env("MAIN_ENQUIRY_NUMBER", "8310433838"))
        self.agent_name = _env("AGENT_NAME", "Shubh")
        self.agent_numbers = [digits(n) for n in _env("AGENT_NUMBERS", "").split(",") if digits(n)]
        self.backup_number = digits(_env("BACKUP_NUMBER", ""))
        self.outbound_caller_id = digits(_env("OUTBOUND_CALLER_ID", self.main_number))
        # Shubh ka direct number (Sarvam voice agent par) — is par aayi call "direct" hai
        self.agent_direct_number = digits(_env("AGENT_DIRECT_NUMBER", ""))
        self.voice_secret = _env("VOICE_WEBHOOK_SECRET", "") or _env("SYNC_SECRET", "")
        # Khatabook bridge service keys (x-khatabook-key header). Comma se multiple.
        keys = [_env("KHATABOOK_KEY", ""), _env("KHATABOOK_KEY2", ""),
                _env("KHATABOOK_KEYS", "")]
        self.khatabook_keys = [
            part.strip()
            for chunk in keys
            for part in chunk.split(",")
            if part.strip()
        ]
        # Doosre app ke base URLs (outbox push ke liye defaults)
        self.lambda_base_url = _env("LAMBDA_BASE_URL", "").rstrip("/")
        self.khatabook_url = _env("KHATABOOK_URL", "").rstrip("/")
        self.voice_api_key = _env("VOICE_API_KEY", "")

        # Call behaviour
        self.record_calls = _bool("RECORD_CALLS", True)
        self.dial_timeout = int(_env("DIAL_TIMEOUT", "35"))
        self.max_call_seconds = int(_env("MAX_CALL_SECONDS", "3600"))

        # Security
        self.webhook_token = _env("WEBHOOK_TOKEN", "")
        self.sync_secret = _env("SYNC_SECRET", "")
        self.admin_user = _env("ADMIN_USER", "admin")
        # Phase 0: koi default password nahi. Pehle "rgt@2026" chhapa hua tha,
        # isliye jo deploy env bhool jaata tha wo khula pada tha.
        self.admin_password = _env("ADMIN_PASSWORD", "")

        # Phase 0 (fix): import par crash nahi — errors collect karte hain taaki
        # /api/health me wajah dikhe aur login clear 503 de. Login tab bhi band
        # rehta hai jab tak ADMIN_PASSWORD set na ho (fail-closed).
        self.config_errors: list[str] = []
        if not self.admin_password:
            self.config_errors.append("ADMIN_PASSWORD set nahi hai")
        elif self.admin_password == "rgt@2026":
            self.config_errors.append("ADMIN_PASSWORD purana default 'rgt@2026' hai — badlein")
        if not self.webhook_token:
            self.config_errors.append("WEBHOOK_TOKEN set nahi hai (/vobiz/* 503 dega)")
        if not self.sync_secret:
            self.config_errors.append("SYNC_SECRET set nahi hai (sync 503 dega)")
        self.session_hours = int(_env("SESSION_HOURS", "12"))
        self.cookie_secure = _bool("COOKIE_SECURE", False)
        secret = _env("SESSION_SECRET", "")
        self.session_secret = secret or _persisted_secret(self.data_dir)

        # Optional: Sarvam API key for transcript summarisation (rule based fallback)
        self.sarvam_api_key = _env("SARVAM_API_KEY", "")

        # Samvaad (Sarvam Voice Agents) — outbound call + agent info
        self.samvaad_api_key = _env("SAMVAAD_API_KEY", "") or _env("SARVAM_API_KEY", "")
        self.samvaad_org_id = _env("SAMVAAD_ORG_ID", "01a16eb7-a899-74a8-b5c7-6b5aee19abb4")
        self.samvaad_workspace_id = _env("SAMVAAD_WORKSPACE_ID", "01a16eb7-a8ae-7ddb-9246-e461ee4db2f5")
        self.samvaad_app_id = _env("SAMVAAD_APP_ID", "Conversatio-3f2401da-4b9e")
        self.samvaad_deployment_id = _env("SAMVAAD_DEPLOYMENT_ID", "RGT-Gola-Ga-3916e00f-1d1c")
        self.samvaad_outbound_path = _env(
            "SAMVAAD_OUTBOUND_PATH",
            "/api/outbounds/v1/orgs/{org}/workspaces/{ws}/outbounds")
        self.samvaad_app_version = int(_env("SAMVAAD_APP_VERSION", "19"))
        self.samvaad_connection_id = _env("SAMVAAD_CONNECTION_ID", "")
        self.samvaad_agent_number = _env("SAMVAAD_AGENT_NUMBER", "918064269488")
        self.samvaad_webhook_url = _env("SAMVAAD_WEBHOOK_URL", "")
        # agent ke andar jo variable pehle se defined hai, uska naam.
        # Khaali = agent_variables bhejenge hi nahi (Samvaad 422 deta hai).
        self.samvaad_agent_variable = _env("SAMVAAD_AGENT_VARIABLE", "")
        # initial_bot_message override (default off — opening script Samvaad ka rahe)
        self.samvaad_use_overrides = _bool("SAMVAAD_USE_OVERRIDES", False)
        self.samvaad_dry_run = _bool("SAMVAAD_DRY_RUN", True)
        self.mcp_health_url = _env("MCP_HEALTH_URL", "https://rgt-mcp.onrender.com/api/health")

    @property
    def vobiz_configured(self) -> bool:
        return bool(self.vobiz_auth_id and self.vobiz_auth_token)


settings = Settings()
