"""
RGT Gola Gaddi — MCP server for the Sarvam voice agent.

Yeh server Sarvam ke Integrations (MCP) me add hota hai, taaki call ke dauraan
agent yeh tools call kar sake:
  plot_rate, available_plots, office_info, customer_balance, customer_history, save_query

Chalane ka tarika:
    DATABASE_URL=postgresql://... python server.py
    (Render par PORT env khud milta hai; health: GET /api/health, MCP: POST /mcp)

Security:
    MCP_TOKEN set karein to har request me Authorization: Bearer <token> ya ?token= chahiye.
    MCP_PATH se endpoint ka path badal sakte hain (default /mcp).
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import psycopg
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

DATABASE_URL = os.environ.get("DATABASE_URL", "")
MCP_TOKEN = os.environ.get("MCP_TOKEN", "")
MCP_PATH = os.environ.get("MCP_PATH", "/mcp")

# Sarvam (aur koi bhi remote client) apne Host header ke saath aata hai — Render ka
# domain allow karna zaroori hai, warna SDK DNS-rebinding protection 421 deta hai.
mcp = FastMCP(
    "rgt-gola-gaddi",
    stateless_http=True,
    streamable_http_path=MCP_PATH,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=False,
        allowed_hosts=["*"],
        allowed_origins=["*"],
    ),
)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _rows(sql: str, params: tuple = ()) -> list[dict]:
    """Ek query chalao. DB down ho to agent ko saaf message mile."""
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL set nahi hai")
    with psycopg.connect(DATABASE_URL, connect_timeout=10) as conn:
        with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
            cur.execute(sql, params)
            return cur.fetchall() if cur.description else []


def _one(sql: str, params: tuple = ()) -> dict | None:
    rows = _rows(sql, params)
    return rows[0] if rows else None


def _digits(value: str) -> str:
    d = "".join(ch for ch in (value or "") if ch.isdigit())
    if len(d) == 10:
        d = "91" + d
    elif len(d) == 11 and d.startswith("0"):
        d = "91" + d[1:]
    return d


def _last10(value: str) -> str:
    d = _digits(value)
    return d[-10:] if len(d) >= 10 else d


# --------------------------------------------------------------------------
# tools — docstrings hi agent ko batate hain kab call karna hai
# --------------------------------------------------------------------------

@mcp.tool()
def plot_rate(size: str) -> str:
    """Plot ka current rate batata hai.

    Jab caller rate, kimat ya price poochhe tab call karein.
    size: plot ka size jaise "40x60", "50x80", "30x50". Agar caller size na bataye to khali string bhejein.
    """
    size = (size or "").strip()
    if size:
        row = _one(
            "SELECT answer FROM kb_entries WHERE active = 1 AND category = 'price' "
            "AND (question ILIKE %s OR answer ILIKE %s OR COALESCE(tags,'') ILIKE %s) "
            "ORDER BY priority DESC, id DESC LIMIT 1",
            (f"%{size}%", f"%{size}%", f"%{size}%"),
        )
        if row:
            return row["answer"]
        return f"{size} size ka rate system me nahi mila. Office se confirm karna padega."
    row = _one(
        "SELECT answer FROM kb_entries WHERE active = 1 AND category = 'price' "
        "ORDER BY priority DESC, id DESC LIMIT 1"
    )
    return row["answer"] if row else "Abhi rate system me nahi hai."


@mcp.tool()
def available_plots() -> str:
    """Kaunse plot available hain — jab caller availability ya possession poochhe tab call karein."""
    rows = _rows(
        "SELECT question, answer FROM kb_entries WHERE active = 1 "
        "AND category = 'availability' ORDER BY priority DESC, id DESC LIMIT 3"
    )
    if not rows:
        return "Availability ki jaankari abhi system me nahi hai."
    return " | ".join(f"{r['question']}: {r['answer']}" for r in rows)


@mcp.tool()
def office_info() -> str:
    """Office ka address, timing aur site visit ki jaankari — location ya visit wale sawaal par call karein."""
    rows = _rows(
        "SELECT answer FROM kb_entries WHERE active = 1 "
        "AND category IN ('location', 'general') ORDER BY priority DESC, id DESC LIMIT 3"
    )
    if not rows:
        return "Office ki jaankari abhi system me nahi hai."
    return " | ".join(r["answer"] for r in rows)


@mcp.tool()
def customer_balance(phone: str) -> str:
    """Customer ka pending balance (Khatabook se). Payment, kist ya baaki paisa poochhne par call karein.

    phone: caller ka number (agent variable se — jaise caller ke number).
    """
    row = _one(
        "SELECT name, outstanding FROM customers WHERE phone LIKE %s LIMIT 1",
        (f"%{_last10(phone)}",),
    )
    if not row:
        return "Yeh number system me nahi mila."
    name = row["name"] or "Aapka"
    amount = float(row["outstanding"] or 0)
    if amount <= 0:
        return f"{name} ka koi pending balance nahi hai."
    return f"{name} ka pending balance ₹{amount:,.0f} hai."


@mcp.tool()
def customer_history(phone: str) -> str:
    """Customer ki purani calls aur pichhli enquiry — jab caller kahe "pehle baat hui thi" tab call karein."""
    number = _last10(phone)
    calls = _rows(
        "SELECT status, query_type, started_at FROM calls "
        "WHERE from_number LIKE %s ORDER BY started_at DESC LIMIT 3",
        (f"%{number}",),
    )
    enquiry = _one(
        "SELECT query_text, status, answer_text FROM enquiries "
        "WHERE phone LIKE %s ORDER BY id DESC LIMIT 1",
        (f"%{number}",),
    )
    if not calls and not enquiry:
        return "Is number se koi purani call ya enquiry nahi hai."
    bits = []
    for call in calls:
        bits.append(f"{call['started_at'][:10]} — {call['status']}, {call['query_type']}")
    if enquiry:
        bits.append(f"pichhli enquiry: {enquiry['query_text']} ({enquiry['status']})")
    return " | ".join(bits)


@mcp.tool()
def save_query(phone: str, question: str) -> str:
    """Caller ka sawaal record karta hai jab system ke paas jawab na ho.

    phone: caller ka number, question: caller ne jo poochha (Hinglish me).
    """
    number = _digits(phone)
    question = (question or "").strip()
    if not number or not question:
        return "Sawaal record nahi hua — number ya sawaal khaali hai."
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    row = _one(
        "INSERT INTO enquiries (source, phone, query_text, status, created_at, updated_at) "
        "VALUES ('sarvam_call', %s, %s, 'open', %s, %s) RETURNING id",
        (number, question[:600], stamp, stamp),
    )
    return f"Sawaal darj ho gaya (id {row['id'] if row else '—'}). Team follow-up karegi."


# --------------------------------------------------------------------------
# ASGI app: MCP + health
# --------------------------------------------------------------------------

_inner = mcp.streamable_http_app()


def _valid_keys() -> list[str]:
    """MCP_TOKEN me comma se ek se zyada key (rotation ke liye)."""
    return [k.strip() for k in MCP_TOKEN.split(",") if k.strip()]


def _request_keys(scope) -> list[str]:
    """Client key kahan bhej sakta hai — sab jagah check karte hain."""
    headers = dict(scope.get("headers") or [])

    def header(name: bytes) -> str:
        return headers.get(name, b"").decode().strip()

    found = []
    auth = header(b"authorization")
    if auth:
        found.append(auth[7:].strip() if auth.lower().startswith("bearer ") else auth)
    for name in (b"x-api-key", b"api-key", b"x-mcp-key", b"x-auth-token"):
        value = header(name)
        if value:
            found.append(value)
    for pair in scope.get("query_string", b"").decode().split("&"):
        key, _, value = pair.partition("=")
        if key in {"token", "key", "api_key", "apiKey"} and value:
            found.append(value)
    return found


class TokenGuard:
    """API key ya Bearer token — jo bhi client bheje, chalta hai.

    MCP_TOKEN set ho to key ke bina koi request andar nahi jaati.
    """

    def __init__(self, app):
        self.app = app

    # Health check aur root par auth nahi — Render ka health check isi par chalta hai
    OPEN_PATHS = {"/api/health", "/"}

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "") if scope["type"] == "http" else ""
        if scope["type"] == "http" and MCP_TOKEN and path not in self.OPEN_PATHS:
            valid = _valid_keys()
            given = _request_keys(scope)
            if not any(key in valid for key in given):
                response = JSONResponse(
                    {"error": "unauthorized", "hint": "Bearer token ya X-API-Key bhejein"},
                    status_code=401,
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


async def health(request):
    return JSONResponse({
        "status": "ok",
        "server": "rgt-mcp",
        "mcp_path": MCP_PATH,
        "auth": bool(MCP_TOKEN),
        "auth_modes": ["Authorization: Bearer", "X-API-Key", "?token="],
        "database": bool(DATABASE_URL),
        "tools": ["plot_rate", "available_plots", "office_info",
                  "customer_balance", "customer_history", "save_query"],
    })


@asynccontextmanager
async def _lifespan(app):
    """FastMCP ka session manager — iske bina MCP calls 500 dete hain."""
    async with mcp.session_manager.run():
        yield


app = TokenGuard(Starlette(
    routes=[Route("/api/health", health), Mount("/", app=_inner)],
    lifespan=_lifespan,
))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
