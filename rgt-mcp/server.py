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

def _kb(category: str, limit: int = 3) -> list[dict]:
    return _rows(
        "SELECT question, answer FROM kb_entries WHERE COALESCE(active, 1) = 1 "
        "AND category = %s ORDER BY priority DESC, id DESC LIMIT %s",
        (category, limit),
    )


def _kb_like(text: str, categories: tuple[str, ...], limit: int = 3) -> list[dict]:
    like = f"%{text}%"
    return _rows(
        "SELECT question, answer FROM kb_entries WHERE COALESCE(active, 1) = 1 "
        "AND category = ANY(%s) "
        "AND (COALESCE(question,'') ILIKE %s OR COALESCE(answer,'') ILIKE %s "
        "OR COALESCE(tags,'') ILIKE %s) "
        "ORDER BY priority DESC, id DESC LIMIT %s",
        (list(categories), like, like, like, limit),
    )


@mcp.tool()
def plot_rate(size: str) -> str:
    """Plot ka current rate batata hai.

    Jab caller rate, kimat, price ya "kitne ka hai" poochhe tab call karein.
    size: plot ka size jaise "40x60", "50x80", "30x50". Size na bataye to khali string bhejein.
    """
    size = (size or "").strip()
    if size:
        rows = _kb_like(size, ("price",), 2)
        if rows:
            return " ".join(r["answer"] for r in rows)
        rows = _kb("price", 3)
        if rows:
            return ("Is size ka alag rate nahi hai. Hamare rates: "
                    + " | ".join(r["answer"] for r in rows))
        return "Rate system me nahi hai — office se confirm karna padega."
    rows = _kb("price", 3)
    return " | ".join(r["answer"] for r in rows) if rows else "Abhi rate system me nahi hai."


@mcp.tool()
def plot_inventory(size: str) -> str:
    """Kaunse plot available hain, possession kab milega — availability ke sawaal par call karein.

    size: "40x60" jaisa size, ya khali string.
    """
    size = (size or "").strip()
    rows = _kb_like(size, ("availability",), 3) if size else _kb("availability", 3)
    if not rows:
        rows = _kb("availability", 3)
    if not rows:
        return "Availability ki jaankari abhi system me nahi hai."
    return " | ".join(f"{r['question']}: {r['answer']}" for r in rows)


@mcp.tool()
def office_info() -> str:
    """Office ka address, timing, site visit aur location — "kahan hai", "kab khulta hai", "site dikhao" par call karein."""
    rows = _kb("location", 2) + _kb("general", 2)
    if not rows:
        return "Office ki jaankari abhi system me nahi hai."
    return " | ".join(r["answer"] for r in rows)


@mcp.tool()
def documents_checklist() -> str:
    """Registry, kagaz, documentation — "registry kab hogi", "kya documents lagenge" par call karein."""
    rows = _kb("documents", 3)
    return " | ".join(r["answer"] for r in rows) if rows else "Documents ki jaankari system me nahi hai."


@mcp.tool()
def payment_plan(amount: float, months: int = 12) -> str:
    """Kist / EMI ka hisaab — "har mahine kitna dena hoga" par call karein.

    amount: total rashi (rupees me), months: kitne mahine (default 12).
    """
    try:
        amount = float(amount)
        months = int(months or 12)
    except (TypeError, ValueError):
        return "Amount ya months sahi nahi hai."
    if amount <= 0 or months <= 0 or months > 120:
        return "Amount ya months sahi nahi hai."
    emi = amount / months
    return (f"₹{amount:,.0f} ko {months} mahine me baantne par har mahine lagbhag "
            f"₹{emi:,.0f} banega. Booking par jo pay kiya wo isse kam ho jayega.")


@mcp.tool()
def customer_balance(phone: str) -> str:
    """Customer ka pending balance (Khatabook). Payment, kist ya "kitna baaki hai" par call karein.

    phone: caller ka number (agent variable se).
    """
    number = _last10(phone)
    row = _one(
        "SELECT name, outstanding FROM customers WHERE phone LIKE %s LIMIT 1", (f"%{number}",)
    )
    if not row:
        row = _one(
            "SELECT party_name AS name, balance AS outstanding FROM ledger "
            "WHERE phone LIKE %s ORDER BY id DESC LIMIT 1", (f"%{number}",)
        )
    if not row:
        return "Yeh number system me nahi mila — payment ki jaankari office se milegi."
    name = row["name"] or "Aapka"
    amount = float(row["outstanding"] or 0)
    if amount <= 0:
        return f"{name} ka koi pending balance nahi hai."
    return f"{name} ka pending balance ₹{amount:,.0f} hai."


@mcp.tool()
def customer_history(phone: str) -> str:
    """Customer ki purani calls aur pichhli enquiry — "pehle baat hui thi" par call karein."""
    number = _last10(phone)
    calls = _rows(
        "SELECT status, query_type, started_at FROM calls "
        "WHERE from_number LIKE %s ORDER BY started_at DESC LIMIT 3", (f"%{number}",)
    )
    enquiry = _one(
        "SELECT query_text, status FROM enquiries WHERE phone LIKE %s ORDER BY id DESC LIMIT 1",
        (f"%{number}",),
    )
    if not calls and not enquiry:
        return "Is number se koi purani call ya enquiry nahi hai."
    bits = [f"{c['started_at'][:10]} — {c['status']}, {c['query_type']}" for c in calls]
    if enquiry:
        bits.append(f"pichhli enquiry: {enquiry['query_text']} ({enquiry['status']})")
    return " | ".join(bits)


@mcp.tool()
def site_visit_booking(phone: str, date_text: str, time_text: str = "") -> str:
    """Site visit ka time fix karta hai — jab caller site dekhna chahe tab call karein.

    phone: caller ka number, date_text: jaise "kal" ya "25 December", time_text: jaise "11 baje".
    """
    number = _digits(phone)
    when = " ".join(x for x in [date_text, time_text] if x).strip()
    if not number or not when:
        return "Visit fix nahi hua — number ya time khaali hai."
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _one(
        "INSERT INTO enquiries (source, phone, query_text, query_type, status, created_at, updated_at) "
        "VALUES ('site_visit', %s, %s, 'location', 'answered', %s, %s) RETURNING id",
        (number, f"Site visit: {when}"[:600], stamp, stamp),
    )
    _one(
        "INSERT INTO plan_items (phone, name, priority, reason, query_type, status, created_at, updated_at) "
        "VALUES (%s, '', 90, %s, 'location', 'pending', %s, %s) RETURNING id",
        (number, f"Site visit {when}"[:200], stamp, stamp),
    )
    return f"Site visit {when} ke liye note kar liya. Team confirm karne call karegi."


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


@mcp.tool()
def handoff_to_human(phone: str, reason: str) -> str:
    """Shubh/team ko turant callback ke liye bhejta hai — jab caller naraz ho ya case mushkil ho."""
    number = _digits(phone)
    if not number:
        return "Number ke bina handoff nahi ho sakta."
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _one(
        "INSERT INTO plan_items (phone, name, priority, reason, query_type, status, created_at, updated_at) "
        "VALUES (%s, '', 100, %s, 'general', 'pending', %s, %s) RETURNING id",
        (number, f"Callback: {(reason or '')[:180]}", stamp, stamp),
    )
    return "Team ko callback ke liye bhej diya — Shubh ji jaldi call karenge."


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
