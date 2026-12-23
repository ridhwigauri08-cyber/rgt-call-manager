"""Postgres (Neon.tech) data layer.

SQL har jagah `?` placeholder se likha jata hai aur yahan `%s` me badal jata hai,
taaki query code portable rahe. Timestamps ISO-8601 TEXT me rakhe hain — sorting
theek rehti hai aur timezone ka jhanjhat nahi hota.

Local dev/test me DATABASE_URL khaali chhod dein to yeh SQLite par gir jata hai
(sirf demo ke liye); production me Neon ka DATABASE_URL rakhein.
"""
from __future__ import annotations

import json
import re
import sqlite3
from decimal import Decimal
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import settings

IST = timezone(timedelta(hours=5, minutes=30))
SCHEMA_PATH = Path(__file__).with_name("schema.sql")
SCHEMA_SQLITE = Path(__file__).with_name("schema_sqlite.sql")

CALL_FIELDS = {
    "call_uuid", "direction", "from_number", "to_number", "agent_name",
    "agent_number", "status", "query_type", "intent_score", "transcript",
    "summary", "notes", "disposition", "recording_url", "recording_id",
    "duration", "bill_duration", "hangup_cause", "started_at", "answered_at",
    "ended_at", "plan_item_id",
}

_USE_PG = bool(settings.database_url)
_pool = None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def to_ist(value: str | None, fmt: str = "%d/%m/%Y %I:%M %p") -> str:
    if not value:
        return "—"
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return str(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST).strftime(fmt)


def to_ist_input(value: str | None) -> str:
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST).strftime("%Y-%m-%dT%H:%M")


def fmt_duration(seconds) -> str:
    try:
        total = int(seconds or 0)
    except (TypeError, ValueError):
        return "0:00"
    return f"{total // 60}:{total % 60:02d}"


# --------------------------------------------------------------------------
# connections
# --------------------------------------------------------------------------

def backend() -> str:
    """Kaunsa database chal raha hai — health check me dikhta hai."""
    return "postgres" if _USE_PG else "sqlite"


def ping() -> bool:
    """DB se ek query — connection zinda hai ya nahi."""
    try:
        q1("SELECT 1 AS ok")
        return True
    except Exception:
        return False


def _get_pool():
    global _pool
    if _pool is None:
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        _pool = ConnectionPool(
            conninfo=settings.database_url,
            min_size=1,
            max_size=settings.db_pool_size,
            kwargs={"row_factory": dict_row},
            open=True,
            timeout=15,
        )
    return _pool


def _sql(text: str) -> str:
    """Placeholder translation — sirf Postgres ke liye.

    Phase 2C (CM-R8): pehle ye har backend par chalta tha, isliye SQLite ko `%s` milta tha
    aur 'near "%": syntax error' aata tha. Documented local mode chalta hi nahi tha.
    """
    if _USE_PG:
        return text.replace("?", "%s")
    return text


def _sqlite_conn():
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(settings.db_path), timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db():
    if _USE_PG:
        with _get_pool().connection() as conn:
            yield conn
        return
    conn = _sqlite_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _normalise(row) -> dict:
    """Postgres NUMERIC -> float, taaki JSON me seedha ja sake."""
    data = dict(row)
    for key, value in data.items():
        if isinstance(value, Decimal):
            data[key] = float(value)
    return data


def _run(conn, sql: str, params: tuple):
    """Params khaali ho to bina params chalao — SQL me literal % ho sakta hai."""
    text = _sql(sql)
    return conn.execute(text, params) if params else conn.execute(text)


def q(sql: str, params: tuple = ()) -> list[dict]:
    with db() as conn:
        cur = _run(conn, sql, params)
        return [_normalise(row) for row in cur.fetchall()]


def q1(sql: str, params: tuple = ()) -> dict | None:
    rows = q(sql, params)
    return rows[0] if rows else None


def ex(sql: str, params: tuple = ()) -> int:
    """INSERT par naya id, warna affected rows."""
    text = _sql(sql).strip().rstrip(";")
    is_insert = text.upper().startswith("INSERT")
    table = _insert_table(text)
    with db() as conn:
        if is_insert and table not in _NO_ID_TABLES and "RETURNING" not in text.upper():
            text = text + " RETURNING id"
        cur = conn.execute(text, params) if params else conn.execute(text)
        if is_insert:
            try:
                row = cur.fetchone()
            except Exception:
                return 0
            if not row:
                return 0
            return row[0] if isinstance(row, tuple) else row.get("id", 0)
        return cur.rowcount


_NO_ID_TABLES = {"settings"}


def _insert_table(sql: str) -> str:
    """INSERT INTO <table> se table ka naam (id check ke liye)."""
    parts = sql.split()
    for index, word in enumerate(parts):
        if word.upper() == "INTO" and index + 1 < len(parts):
            return parts[index + 1].strip("(\"`")
    return ""


def init_db() -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    schema = (SCHEMA_PATH if _USE_PG else SCHEMA_SQLITE).read_text(encoding="utf-8")
    with db() as conn:
        for statement in _split_sql(schema):
            conn.execute(statement)
        _migrate(conn)
    seed_defaults()


def _split_sql(script: str) -> list[str]:
    lines = [line for line in script.splitlines() if not line.strip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


def _migrate(conn) -> None:
    """Purane database par naye columns jodna."""
    if _USE_PG:
        exists = conn.execute(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'plan_items' AND column_name = 'origin'"
        ).fetchone()
        if not exists:
            conn.execute("ALTER TABLE plan_items ADD COLUMN origin TEXT DEFAULT 'forwarded'")
    else:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(plan_items)")}
        if "origin" not in cols:
            conn.execute("ALTER TABLE plan_items ADD COLUMN origin TEXT DEFAULT 'forwarded'")


# --------------------------------------------------------------------------
# settings
# --------------------------------------------------------------------------

def get_setting(key: str, default: str | None = None) -> str | None:
    row = q1("SELECT value FROM settings WHERE key = ?", (key,))
    if row and row["value"] is not None:
        return row["value"]
    return default


def set_setting(key: str, value) -> None:
    ex(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (key, "" if value is None else str(value)),
    )


def setting_list(key: str, fallback: list[str] | None = None) -> list[str]:
    raw = get_setting(key)
    if raw is None:
        return list(fallback or [])
    try:
        value = json.loads(raw)
        return [str(v) for v in value]
    except (json.JSONDecodeError, TypeError):
        return [v.strip() for v in str(raw).split(",") if v.strip()]


def set_setting_list(key: str, values: list[str]) -> None:
    set_setting(key, json.dumps([v for v in values if v]))


def agent_numbers() -> list[str]:
    return setting_list("agent_numbers", settings.agent_numbers)


def backup_number() -> str:
    return get_setting("backup_number", settings.backup_number) or ""


def greeting_text() -> str:
    return get_setting(
        "greeting_text",
        f"{settings.org_name} me aapka swagat hai. Kripya line par bane rahein, "
        f"hum aapka call hamari team se jod rahe hain.",
    ) or ""


def seed_defaults() -> None:
    if get_setting("agent_numbers") is None:
        set_setting_list("agent_numbers", settings.agent_numbers)
    if get_setting("greeting_text") is None:
        set_setting("greeting_text", greeting_text())
    if get_setting("outbound_mode") is None:
        set_setting("outbound_mode", "agent_first")
    if get_setting("business_hours") is None:
        set_setting("business_hours", "09:30-19:00")
    if get_setting("org_name") is None:
        set_setting("org_name", settings.org_name)
    if get_setting("main_number") is None:
        set_setting("main_number", settings.main_number)


# --------------------------------------------------------------------------
# calls
# --------------------------------------------------------------------------

def get_or_create_call(
    call_uuid: str,
    direction: str = "inbound",
    from_number: str = "",
    to_number: str = "",
    agent_name: str = "",
    agent_number: str = "",
) -> dict:
    row = q1("SELECT * FROM calls WHERE call_uuid = ?", (call_uuid,))
    if row:
        return row
    stamp = now_iso()
    ex(
        "INSERT INTO calls (call_uuid, direction, from_number, to_number, agent_name, "
        "agent_number, status, started_at, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, 'ringing', ?, ?, ?) "
        "ON CONFLICT (call_uuid) DO NOTHING",
        (call_uuid, direction, from_number, to_number, agent_name, agent_number,
         stamp, stamp, stamp),
    )
    return q1("SELECT * FROM calls WHERE call_uuid = ?", (call_uuid,)) or {}


def update_call(call_id: int, **fields) -> None:
    clean = {k: v for k, v in fields.items() if k in CALL_FIELDS}
    if not clean:
        return
    clean["updated_at"] = now_iso()
    sets = ", ".join(f"{k} = ?" for k in clean)
    ex(f"UPDATE calls SET {sets} WHERE id = ?", tuple(clean.values()) + (call_id,))


_SECRET_RE = re.compile(r"(?i)\b(token|key|api_key|apikey|secret|password|auth)=([^&\s\"'\\]+)")


def redact(text: str) -> str:
    """Phase 2C-2 (SEC-15): URL/JSON me aaye token-key-secret ko mask karo.

    Pehle call_events me poora webhook body (token ke saath) plain pada rehta tha —
    DB dekho to koi bhi live key copy kar sakta tha.
    """
    if not text:
        return text
    return _SECRET_RE.sub(lambda m: m.group(1) + "=***", text)


def add_event(call_uuid: str, event: str, payload: dict | str) -> None:
    body = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    body = redact(body)
    ex(
        "INSERT INTO call_events (call_uuid, event, payload, created_at) VALUES (?, ?, ?, ?)",
        (call_uuid, event, body[:20000], now_iso()),
    )


def list_calls(
    direction: str = "",
    status: str = "",
    query_type: str = "",
    search: str = "",
    days: int = 0,
    limit: int = 200,
) -> list[dict]:
    sql = "SELECT * FROM calls WHERE 1 = 1"
    params: list = []
    if direction:
        sql += " AND direction = ?"
        params.append(direction)
    if status:
        sql += " AND status = ?"
        params.append(status)
    if query_type:
        sql += " AND query_type = ?"
        params.append(query_type)
    if search:
        like = f"%{search}%"
        sql += " AND (from_number LIKE ? OR to_number LIKE ? OR COALESCE(notes, '') LIKE ?)"
        params.extend([like, like, like])
    if days:
        sql += " AND started_at >= ?"
        params.append(window_start(days))
    sql += " ORDER BY started_at DESC LIMIT ?"
    params.append(limit)
    return q(sql, tuple(params))


def window_start(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")


def get_call(call_id: int) -> dict | None:
    return q1("SELECT * FROM calls WHERE id = ?", (call_id,))


def call_by_uuid(call_uuid: str) -> dict | None:
    return q1("SELECT * FROM calls WHERE call_uuid = ?", (call_uuid,))


# --------------------------------------------------------------------------
# customers
# --------------------------------------------------------------------------

def upsert_customer(phone: str, name: str = "", source: str = "",
                    outstanding: float | None = None, tags: str = "") -> dict | None:
    from .config import digits

    phone = digits(phone)
    if not phone:
        return None
    stamp = now_iso()
    row = q1("SELECT * FROM customers WHERE phone = ?", (phone,))
    if row:
        fields: dict = {}
        if name and not row.get("name"):
            fields["name"] = name
        if source and not row.get("source"):
            fields["source"] = source
        if outstanding is not None:
            fields["outstanding"] = outstanding
        if tags:
            fields["tags"] = tags
        if fields:
            fields["updated_at"] = stamp
            sets = ", ".join(f"{k} = ?" for k in fields)
            ex(f"UPDATE customers SET {sets} WHERE id = ?",
               tuple(fields.values()) + (row["id"],))
        return q1("SELECT * FROM customers WHERE id = ?", (row["id"],))
    ex(
        "INSERT INTO customers (phone, name, source, tags, outstanding, first_call_at, "
        "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (phone) DO NOTHING",
        (phone, name, source, tags, outstanding or 0, stamp, stamp, stamp),
    )
    return q1("SELECT * FROM customers WHERE phone = ?", (phone,))


def refresh_customer(phone: str, query_type: str = "", when: str = "") -> None:
    from .config import digits

    phone = digits(phone)
    if not phone:
        return
    upsert_customer(phone, source="call")
    total = q1("SELECT COUNT(*) AS n FROM calls WHERE from_number = ? AND direction = 'inbound'",
               (phone,)) or {"n": 0}
    ex(
        "UPDATE customers SET call_count = ?, last_query_type = COALESCE(NULLIF(?, ''), "
        "last_query_type), last_call_at = COALESCE(NULLIF(?, ''), last_call_at), "
        "updated_at = ? WHERE phone = ?",
        (total["n"], query_type, when, now_iso(), phone),
    )


def get_customer(phone: str) -> dict | None:
    from .config import digits

    return q1("SELECT * FROM customers WHERE phone = ?", (digits(phone),))


# --------------------------------------------------------------------------
# stats
# --------------------------------------------------------------------------

def call_stats(days: int = 30) -> dict:
    since = window_start(days)
    base = q1(
        "SELECT COUNT(*) AS total, "
        "SUM(CASE WHEN status = 'answered' THEN 1 ELSE 0 END) AS answered, "
        "SUM(CASE WHEN status IN ('missed', 'no_answer', 'failed') THEN 1 ELSE 0 END) AS missed, "
        "COALESCE(AVG(CASE WHEN status = 'answered' THEN duration END), 0) AS avg_duration, "
        "COUNT(DISTINCT from_number) AS callers "
        "FROM calls WHERE direction = 'inbound' AND started_at >= ?",
        (since,),
    ) or {}
    total = base.get("total") or 0
    answered = base.get("answered") or 0
    # Phase 2C (BUG-07): started_at UTC me store hota hai, isliye 'aaj' bhi UTC din se
    # compare karo. Pehle IST ki date UTC string se milayi ja rahi thi — raat 00:00-05:30
    # IST ke calls galat din me ginte the.
    today = q1(
        "SELECT COUNT(*) AS n FROM calls WHERE direction = 'inbound' AND substr(started_at, 1, 10) = ?",
        (datetime.now(timezone.utc).strftime("%Y-%m-%d"),),
    ) or {"n": 0}
    return {
        "total": total,
        "answered": answered,
        "missed": base.get("missed") or 0,
        "avg_duration": int(base.get("avg_duration") or 0),
        "callers": base.get("callers") or 0,
        "answer_rate": round((answered / total) * 100) if total else 0,
        "today": today["n"],
    }


def query_breakdown(days: int = 30) -> list[dict]:
    rows = q(
        "SELECT COALESCE(NULLIF(query_type, ''), 'general') AS query_type, COUNT(*) AS n "
        "FROM calls WHERE direction = 'inbound' AND started_at >= ? "
        "GROUP BY 1 ORDER BY n DESC",
        (window_start(days),),
    )
    total = sum(r["n"] for r in rows) or 1
    for r in rows:
        r["pct"] = round(r["n"] * 100 / total)
    return rows


def hourly_breakdown(days: int = 30) -> list[dict]:
    rows = q(
        "SELECT started_at FROM calls WHERE direction = 'inbound' AND started_at >= ?",
        (window_start(days),),
    )
    buckets = {h: 0 for h in range(24)}
    for row in rows:
        try:
            dt = datetime.fromisoformat(row["started_at"]).astimezone(IST)
        except (ValueError, TypeError):
            continue
        buckets[dt.hour] += 1
    peak = max(buckets.values()) or 1
    return [{"hour": h, "n": buckets[h], "pct": round(buckets[h] * 100 / peak)} for h in range(24)]
