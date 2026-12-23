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

import json
import time
import os
import urllib.error
import urllib.parse
import urllib.request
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
# Indus/Sarvam connector MCP par 401 dekhe to OAuth discovery maangta hai
# ("could not discover OAuth endpoints"). Default open — tools apne DB tak hi hain.
# Phase 0: pehle default "1" tha, yaani MCP server internet par khula rehta tha
# (kisi bhi phone ka naam/balance, aur write tools). Ab default band hai.
MCP_ALLOW_OPEN = os.environ.get("MCP_ALLOW_OPEN", "0") not in ("0", "false", "False", "")
CALL_MANAGER_URL = os.environ.get("CALL_MANAGER_URL", "").rstrip("/")
CALL_MANAGER_TOKEN = os.environ.get("CALL_MANAGER_TOKEN", "")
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
# tools — mandi/kisan tools (Samvaad agent ke same naam)
# Docstrings hi agent ko batate hain kab call karna hai.
# --------------------------------------------------------------------------

CROPS = ["गेहूं", "धान", "महीन", "मंसूरी", "मोटा धान", "हाइब्रिड धान",
         "रुपाली धान", "सोनम धान", "मक्का", "अरहर"]


def _kb_rows(category: str, limit: int = 5) -> list[dict]:
    return _rows(
        "SELECT question, answer, tags FROM kb_entries "
        "WHERE COALESCE(active, 1) = 1 AND category = %s "
        "ORDER BY priority DESC, id DESC LIMIT %s",
        (category, limit),
    )


def _kb_search(text: str, categories: tuple[str, ...], limit: int = 3) -> list[dict]:
    like = f"%{text}%"
    return _rows(
        "SELECT question, answer FROM kb_entries WHERE COALESCE(active, 1) = 1 "
        "AND category = ANY(%s) AND (COALESCE(question,'') ILIKE %s "
        "OR COALESCE(answer,'') ILIKE %s OR COALESCE(tags,'') ILIKE %s) "
        "ORDER BY priority DESC, id DESC LIMIT %s",
        (list(categories), like, like, like, limit),
    )


@mcp.tool()
def get_rate(crop: str) -> str:
    """Aaj ka mandi rate — crop ya variety ka naam dein (jaise गेहूं, मंसूरी, मक्का, अरहर).

    Rate, min-max aur ek line ka bhav lautata hai. Exact naam pata na ho to
    pehle list_crops call karein.
    """
    crop = (crop or "").strip()
    if not crop:
        return "Crop ka naam batayein — jaise गेहूं, धान, मक्का या अरहर."
    rows = _kb_search(crop, ("price",), 2)
    if rows:
        return " ".join(r["answer"] for r in rows)
    rows = _kb_rows("price", 2)
    if rows:
        return (f"{crop} ka alag rate KB me nahi hai. Live rate ke liye mandi backend "
                "(Lambda /voice/rate) se check karein. " + " | ".join(r["answer"] for r in rows))
    return "Live rate mandi backend se milta hai — KB me abhi rate entry nahi hai."


@mcp.tool()
def list_crops() -> str:
    """Kaunse crop ke rate available hain — rate poochhne se pehle ya naam confirm karne ke liye call karein."""
    rows = _kb_rows("price", 20)
    found = []
    for row in rows:
        hay = f"{row.get('question','')} {row.get('answer','')} {row.get('tags','')}"
        for crop in CROPS:
            if crop in hay and crop not in found:
                found.append(crop)
    if not found:
        return "Available crops: " + ", ".join(CROPS) + " (live rate mandi backend se aata hai)"
    return "Available crops: " + ", ".join(found)


@mcp.tool()
def get_info(topic: str) -> str:
    """Timing, address, buying terms (net, kharcha, deposit), jhaari, payment process,
    kya le kar aana hai, deposit sale, godown charge — in topics ki jaankari.

    topic: caller ne jo poochha (jaise "timing", "address", "kharcha", "payment").
    """
    topic = (topic or "").strip()
    if topic:
        rows = _kb_search(topic, ("general", "location"), 2)
        if rows:
            return " | ".join(r["answer"] for r in rows)
    rows = _kb_rows("general", 3)
    return (" | ".join(r["answer"] for r in rows) if rows
            else "Is topic ki jaankari system me nahi hai.")


@mcp.tool()
def get_farmer(phone: str) -> str:
    """Farmer ka purana record mobile number se — naam, gaon, pending balance.

    phone: caller ka 10 digit mobile number.
    """
    number = _last10(phone)
    row = _one(
        "SELECT name, outstanding, call_count, last_query_type FROM customers "
        "WHERE phone LIKE %s LIMIT 1", (f"%{number}",)
    )
    if not row:
        return "Is number se koi purana record nahi mila."
    bits = [f"naam: {row['name'] or '—'}"]
    if row["call_count"]:
        bits.append(f"pichhli calls: {row['call_count']}")
    if row["last_query_type"]:
        bits.append(f"pichhla sawaal: {row['last_query_type']}")
    amount = float(row["outstanding"] or 0)
    if amount:
        bits.append(f"pending ₹{amount:,.0f}")
    return " | ".join(bits)


@mcp.tool()
def save_lead(name: str, phone: str, crop: str, quantity: str = "") -> str:
    """Naya lead save karta hai — caller ne bechna/khareedna confirm kiya ho tab call karein.

    name: caller ka naam, phone: mobile, crop: fasal, quantity: quintal me (jaise "25").
    """
    number = _digits(phone)
    if not number:
        return "Mobile number ke bina lead save nahi hota."
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    text = f"Lead: {(name or '')[:80]} | {crop or '-'} | {quantity or '-'} quintal"
    row = _one(
        "INSERT INTO enquiries (source, phone, name, product, query_text, query_type, status, created_at, updated_at) "
        "VALUES ('mcp_lead', %s, %s, %s, %s, 'sell', 'open', %s, %s) RETURNING id",
        (number, (name or "")[:120], (crop or "")[:80], text[:600], stamp, stamp),
    )
    return f"Lead save ho gaya (id {row['id'] if row else '—'}). Team call karegi."


@mcp.tool()
def save_query(phone: str, intent: str, summary: str) -> str:
    """Caller ka sawaal follow-up ke liye save karta hai — jawab na mile tab call karein.

    phone: mobile, intent: RATE/SELL/DEPOSIT/PAYMENT/WEIGHMENT/QUALITY/TIMING/COMPLAINT/OTHER,
    summary: ek line me sawaal.
    """
    number = _digits(phone)
    summary = (summary or "").strip()
    if not number or not summary:
        return "Sawaal save nahi hua — number ya summary khaali hai."
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    row = _one(
        "INSERT INTO enquiries (source, phone, query_text, query_type, intent, status, created_at, updated_at) "
        "VALUES ('mcp_query', %s, %s, %s, %s, 'open', %s, %s) RETURNING id",
        (number, summary[:600], (intent or "OTHER").upper()[:40], (intent or "OTHER").upper()[:40], stamp, stamp),
    )
    return f"Sawaal darj ho gaya (id {row['id'] if row else '—'}). Team 24 ghante me call karegi."


@mcp.tool()
def save_farmer(name: str, phone: str, address: str = "") -> str:
    """Farmer ka record save/update karta hai — naam, pata aur mobile confirm hone par call karein."""
    number = _digits(phone)
    if not number or not name:
        return "Naam aur mobile dono chahiye."
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _one(
        "INSERT INTO customers (phone, name, source, notes, created_at, updated_at) "
        "VALUES (%s, %s, 'mcp_farmer', %s, %s, %s) "
        "ON CONFLICT (phone) DO UPDATE SET name = EXCLUDED.name, "
        "notes = COALESCE(EXCLUDED.notes, customers.notes), updated_at = EXCLUDED.updated_at "
        "RETURNING id",
        (number, name[:120], (address or "")[:200], stamp, stamp),
    )
    return f"Farmer record save ho gaya — {name}, {number}."


@mcp.tool()
def geocode_village(village: str) -> str:
    """Gaon ka location — weather ya barish wale sawaal se pehle call karein.

    village: gaon ka naam.
    """
    village = (village or "").strip()
    if not village:
        return "Gaon ka naam batayein."
    rows = _kb_search(village, ("weather", "location"), 2)
    if rows:
        return " | ".join(r["answer"] for r in rows)
    return f"{village} ka location system me nahi hai — team se confirm karein."


@mcp.tool()
def get_weather_forecast(village: str = "") -> str:
    """Mausam aur barish ka anumaan — geocode ke baad call karein.

    Note: yeh KB par based salah deta hai; live forecast ke liye Lambda ka
    /weather endpoint use hota hai.
    """
    rows = _kb_search(village, ("weather",), 2) if village else []
    if not rows:
        rows = _kb_rows("weather", 2)
    if not rows:
        return "Mausam ki jaankari abhi system me nahi hai."
    return " | ".join(r["answer"] for r in rows)


@mcp.tool()
def receipt_status(phone: str = "", token: str = "") -> str:
    """Rasid / token ka status — token number ya mobile number (koi ek) chahiye."""
    token = (token or "").strip()
    number = _last10(phone)
    if not token and not number:
        return "Token number ya mobile number batayein."
    if token:
        row = _one(
            "SELECT id, status, query_text FROM enquiries WHERE query_text ILIKE %s "
            "ORDER BY id DESC LIMIT 1", (f"%{token}%",)
        )
        if row:
            return f"Token {token}: {row['status']} — {row['query_text']}"
    return "Rasid ka record is system me nahi hai — mandi ke receipt system se check karna hoga."


@mcp.tool()
def account_info(phone: str = "", account_code: str = "") -> str:
    """Account ka hisaab — account code (KB-XXXXXX) ya mobile number (koi ek)."""
    number = _last10(phone)
    code = (account_code or "").strip()
    row = None
    if code:
        row = _one(
            "SELECT name, outstanding FROM customers WHERE phone LIKE %s LIMIT 1",
            (f"%{code}",)
        )
    if not row and number:
        row = _one(
            "SELECT name, outstanding FROM customers WHERE phone LIKE %s LIMIT 1",
            (f"%{number}",)
        )
    if not row:
        return "Is number ya code se koi account nahi mila."
    entries = _rows(
        "SELECT amount, entry_type FROM ledger WHERE phone LIKE %s ORDER BY id DESC LIMIT 5",
        (f"%{number or code}",)
    )
    paid = sum(float(e["amount"] or 0) for e in entries if str(e["entry_type"]).lower() in ("payment", "paid", "jama"))
    total = sum(float(e["amount"] or 0) for e in entries)
    return (f"{row['name'] or 'Account'}: pending ₹{float(row['outstanding'] or 0):,.0f}, "
            f"entries {len(entries)}, total ₹{total:,.0f}, jama ₹{paid:,.0f}.")


@mcp.tool()
def lookup_account(phone: str) -> str:
    """Mobile se account confirm karna — caller ka naam verify karne ke liye call karein."""
    number = _last10(phone)
    row = _one("SELECT name, outstanding FROM customers WHERE phone LIKE %s LIMIT 1", (f"%{number}",))
    if not row:
        return "Is number se koi account nahi mila."
    return f"{row['name'] or 'Account'} — pending ₹{float(row['outstanding'] or 0):,.0f}."


# --------------------------------------------------------------------------
# call manager tools — live instruction + outbound plan (rgt-mcp ke through)
# --------------------------------------------------------------------------

def _cm(method: str, path: str, body: dict | None = None, timeout: float = 20.0):
    """Call manager API call — service token ke saath."""
    base = CALL_MANAGER_URL
    if not base:
        return None, "CALL_MANAGER_URL set nahi hai"
    url = base + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if CALL_MANAGER_TOKEN:
        req.add_header("X-Sync-Token", CALL_MANAGER_TOKEN)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace")), None
    except urllib.error.HTTPError as exc:
        return None, f"HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:200]}"
    except Exception as exc:
        return None, repr(exc)[:200]


@mcp.tool()
def get_live_instruction(call_uuid: str = "", call_id: int = 0) -> str:
    """Call ke dauraan supervisor ka live instruction laata hai.

    call_uuid: Samvaad ka interaction id (jaise sarvam-abc123). call_id: call manager ka id.
    Dono me se ek dena hai. Har 2-3 turn ke baad call karein.
    """
    query = f"call_id={call_id}" if call_id else f"call_uuid={urllib.parse.quote(call_uuid)}"
    data, error = _cm("GET", f"/api/mcp/agent/instruction?{query}")
    if error:
        return f"Instruction nahi mila: {error}"
    if not data or not data.get("ok"):
        return "Abhi koi naya instruction nahi hai."
    return data.get("speak") or data.get("instruction") or "Abhi koi naya instruction nahi hai."


@mcp.tool()
def get_call_log(call_id: int = 0, call_uuid: str = "") -> str:
    """Chal rahi ya recent call ka log (transcript tail, status, instruction) dikhata hai."""
    if call_id:
        data, error = _cm("GET", f"/api/mcp/live/{call_id}")
    elif call_uuid:
        listing, error = _cm("GET", "/api/mcp/live")
        data = None
        if listing:
            for row in listing.get("calls", []):
                if call_uuid in str(row.get("id")) or call_uuid == str(row.get("call_uuid") or ""):
                    data = {"call": row}
                    break
    else:
        return "call_id ya call_uuid chahiye."
    if error:
        return f"Log nahi mila: {error}"
    call = (data or {}).get("call") or {}
    if not call:
        return "Call nahi mili."
    tail = call.get("transcript_tail") or []
    lines = [
        f"Call #{call.get('id')} · {call.get('direction')} · {call.get('status')}",
        f"Topic: {call.get('query_label')} · {call.get('started_ist')}",
        "Ab tak ki baat:",
    ] + ["  " + str(row)[:160] for row in tail[-10:]]
    if call.get("instruction"):
        lines.append("Live instruction: " + str(call["instruction"])[:300])
    return "\n".join(lines)


@mcp.tool()
def list_outbound_plan(status: str = "") -> str:
    """Outbound plan ke items (naam, phone, topic, priority, status, instruction)."""
    path = "/api/mcp/plan" + (f"?status={urllib.parse.quote(status)}" if status else "")
    data, error = _cm("GET", path)
    if error:
        return f"Plan nahi mila: {error}"
    items = (data or {}).get("items") or []
    if not items:
        return "Plan khaali hai."
    lines = [f"{len(items)} plan items:"]
    for item in items[:25]:
        lines.append(
            f"#{item.get('id')} {item.get('name') or '-'} · {item.get('phone') or '-'} · "
            f"{item.get('query_type') or '-'} · prio {item.get('priority') or 0} · "
            f"{item.get('status') or '-'}"
        )
    return "\n".join(lines)


@mcp.tool()
def get_plan_item(item_id: int) -> str:
    """Ek plan item ki poori detail (instruction ke saath)."""
    data, error = _cm("GET", f"/api/mcp/plan/{item_id}")
    if error:
        return f"Item nahi mila: {error}"
    item = (data or {}).get("item") or {}
    if not item:
        return "Item nahi mila."
    return (
        f"#{item.get('id')} {item.get('name') or '-'}\n"
        f"Phone: {item.get('phone') or '-'}\n"
        f"Topic: {item.get('query_type') or '-'} · Priority: {item.get('priority') or 0}\n"
        f"Status: {item.get('status') or '-'}\n"
        f"Instruction: {item.get('answer_text') or '-'}"
    )


@mcp.tool()
def edit_plan_item(item_id: int, instruction: str = "", priority: int = 0,
                   status: str = "", name: str = "", phone: str = "",
                   query_type: str = "") -> str:
    """Plan item edit karta hai (sirf jo field dena hai wahi badalta hai).

    instruction -> Shubh ke liye call ka prompt, priority -> 0-100, status ->
    pending / calling / called / callback / answered / converted / not_interested / unreachable.
    """
    body: dict = {}
    if instruction:
        body["answer_text"] = instruction
    if priority:
        body["priority"] = priority
    if status:
        body["status"] = status
    if name:
        body["name"] = name
    if phone:
        body["phone"] = phone
    if query_type:
        body["query_type"] = query_type
    if not body:
        return "Kuch badalne ke liye field nahi di."
    data, error = _cm("PATCH", f"/api/mcp/plan/{item_id}", body)
    if error:
        return f"Edit fail: {error}"
    item = (data or {}).get("item") or {}
    return f"Plan item #{item_id} update ho gaya (status: {item.get('status') or '-'})."


@mcp.tool()
def send_live_instruction(call_id: int, instruction: str) -> str:
    """Chal rahi call par Shubh ke liye live instruction bhejta hai."""
    if not instruction.strip():
        return "Instruction khaali hai."
    data, error = _cm("POST", f"/api/mcp/live/{call_id}/instruction",
                      {"instruction": instruction.strip()})
    if error:
        return f"Instruction nahi gaya: {error}"
    return "Instruction bhej diya — Shubh agle turn par padh lega."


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

        # MCP endpoint ko open rakhein jab MCP_ALLOW_OPEN=1 ho:
        # warna connector 401 par OAuth discovery try karta hai aur fail hota hai.
        if MCP_ALLOW_OPEN and (path == MCP_PATH or path.startswith(MCP_PATH + "/")):
            await self.app(scope, receive, send)
            return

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


def _wake_call_manager(max_wait: int = 60) -> bool:
    """Call manager ko jagaо (Render free instance ~50s leta hai)."""
    if not CALL_MANAGER_URL:
        return False
    url = CALL_MANAGER_URL + "/api/health"
    waited = 0
    while waited <= max_wait:
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=25) as response:
                if response.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(10)
        waited += 10
    return False


async def samvaad_health(request):
    return JSONResponse({
        "status": "ok",
        "relay": "samvaad -> rgt-mcp -> call-manager",
        "call_manager": CALL_MANAGER_URL or None,
        "token_set": bool(CALL_MANAGER_TOKEN),
    })


async def samvaad_webhook(request):
    """Samvaad ka call webhook — data call manager ko forward hota hai.

    Samvaad me webhook URL: https://rgt-mcp.onrender.com/samvaad/webhook?token=<MCP_TOKEN>
    """
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "JSON body chahiye"}, status_code=400)

    if not CALL_MANAGER_URL:
        return JSONResponse({"ok": False, "error": "CALL_MANAGER_URL set nahi hai"}, status_code=503)

    url = CALL_MANAGER_URL + "/voice/sarvam"
    if CALL_MANAGER_TOKEN:
        url += "?token=" + CALL_MANAGER_TOKEN

    body = json.dumps(payload).encode("utf-8")

    # Call manager (Render free) so raha ho to pehle jagaо — warna call drop ho jati hai
    _wake_call_manager()

    last_error = ""
    for attempt in range(3):
        req = urllib.request.Request(url, data=body, method="POST")
        req.add_header("Content-Type", "application/json")
        if CALL_MANAGER_TOKEN:
            req.add_header("X-Sync-Token", CALL_MANAGER_TOKEN)
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                text = response.read().decode("utf-8", "replace")
                return JSONResponse({"ok": True, "forwarded": True, "attempt": attempt + 1,
                                     "call_manager": json.loads(text) if text else {}})
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            # 5xx = server jaag raha hai; thoda ruk kar dobara
            last_error = f"{exc.code} {detail}"
            if exc.code < 500:
                return JSONResponse({"ok": False, "status": exc.code, "detail": detail},
                                    status_code=502)
        except Exception as exc:
            last_error = repr(exc)[:200]
        time.sleep(8)

    return JSONResponse({"ok": False, "error": last_error, "attempts": 3}, status_code=502)


async def health(request):
    return JSONResponse({
        "status": "ok",
        "server": "rgt-mcp",
        "mcp_path": MCP_PATH,
        "auth": bool(MCP_TOKEN),
        "auth_modes": ["Authorization: Bearer", "X-API-Key", "?token="],
        "database": bool(DATABASE_URL),
        "tools": ["get_rate", "list_crops", "get_info", "get_farmer", "save_lead",
                  "save_query", "save_farmer", "geocode_village",
                  "get_weather_forecast", "receipt_status", "account_info", "lookup_account"],
        "samvaad_relay": bool(CALL_MANAGER_URL),
    })


@asynccontextmanager
async def _lifespan(app):
    """FastMCP ka session manager — iske bina MCP calls 500 dete hain."""
    async with mcp.session_manager.run():
        yield


app = TokenGuard(Starlette(
    routes=[
        Route("/api/health", health),
        Route("/samvaad/health", samvaad_health),
        Route("/samvaad/webhook", samvaad_webhook, methods=["POST"]),
        Mount("/", app=_inner),
    ],
    lifespan=_lifespan,
))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
