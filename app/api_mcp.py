"""MCP bridge — RGT Call Manager se Samvaad outbound + rgt-mcp status.

Flow (user ka diagram):
    app  ->  call manager backend  ->  Samvaad Instant Outbound  ->  call
    call data  <-  Samvaad webhook / rgt-mcp  <-  Neon

Endpoints:
    GET  /api/mcp/status                 Samvaad + rgt-mcp + DB health
    GET  /api/mcp/plan                   outbound plan list
    POST /api/mcp/plan/generate          naya plan banao
    POST /api/mcp/outbound               call place karo (instruction ke saath)
    POST /api/mcp/instruction            within-call instruction save
    GET  /api/mcp/instruction/{call_id}  instruction padho
    GET  /api/mcp/calls                  inbound + outbound calls
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import analytics, auth, db, kb, leads_bridge, outbound, outbound_ai
from .config import digits, fmt_phone, settings

router = APIRouter()

SAMVAAD_HOST = "https://apps.sarvam.ai"
DEFAULT_OUTBOUND_PATH = "/api/outbounds/v1/orgs/{org}/workspaces/{ws}/outbound-calls"


# ------------------------------------------------------------------ helpers
def _session(request: Request) -> dict:
    data = auth.read_session(request.cookies.get(auth.COOKIE_NAME))
    if not data:
        raise PermissionError("login chahiye")
    return data


def _session_or_service(request: Request) -> dict:
    """Console cookie YA service token (rgt-mcp ke tools ke liye)."""
    data = auth.read_session(request.cookies.get(auth.COOKIE_NAME))
    if data:
        return data
    token = (request.headers.get("x-sync-token") or request.query_params.get("token") or "").strip()
    if settings.sync_secret and token == settings.sync_secret:
        return {"username": "rgt-mcp", "role": "service"}
    raise PermissionError("login chahiye")


def _err(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"ok": False, "error": message}, status_code=status)


def _one(sql: str, params: tuple = ()) -> dict | None:
    rows = db.q(sql, params)
    return rows[0] if rows else None


def _http(method: str, url: str, payload: dict | None = None,
          headers: dict | None = None, timeout: float = 20.0) -> tuple[int, str]:
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=body, method=method)
    request.add_header("Content-Type", "application/json")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except Exception as exc:  # network, DNS, timeout
        return 0, repr(exc)[:300]


def samvaad_headers() -> dict:
    key = settings.samvaad_api_key
    return {"X-API-Key": key} if key else {}


def outbound_url() -> str:
    path = settings.samvaad_outbound_path or DEFAULT_OUTBOUND_PATH
    path = path.replace("{org}", settings.samvaad_org_id).replace("{ws}", settings.samvaad_workspace_id)
    return SAMVAAD_HOST + path


# ------------------------------------------------------------------- status
@router.get("/api/mcp/status")
def mcp_status(request: Request):
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)

    samvaad_code, samvaad_body = _http(
        "GET",
        f"{SAMVAAD_HOST}/api/app-authoring/v1/orgs/{settings.samvaad_org_id}"
        f"/workspaces/{settings.samvaad_workspace_id}/deployments",
        headers=samvaad_headers(),
        timeout=12.0,
    )
    # Render free instance ~50s me jagi hai — ek retry ke saath lamba timeout
    mcp_code, mcp_body = _http("GET", settings.mcp_health_url, timeout=30.0)
    if mcp_code != 200:
        time.sleep(3)
        mcp_code, mcp_body = _http("GET", settings.mcp_health_url, timeout=30.0)

    try:
        calls_total = _one("SELECT COUNT(*) AS n FROM calls")["n"]
        db_ok = True
    except Exception:
        calls_total, db_ok = 0, False

    return {
        "ok": True,
        "samvaad": {
            "reachable": samvaad_code == 200,
            "status": samvaad_code,
            "agents": len((json.loads(samvaad_body).get("items") or [])) if samvaad_code == 200 else 0,
        },
        "mcp": {
            "reachable": mcp_code == 200,
            "status": mcp_code,
            "url": settings.mcp_health_url,
            "error": "" if mcp_code == 200 else str(mcp_body)[:160],
        },
        "database": {"ok": db_ok, "calls": calls_total},
        "caller_id": settings.outbound_caller_id,
        "dry_run": settings.samvaad_dry_run,
    }


# --------------------------------------------------------------------- plan
@router.get("/api/mcp/plan")
def mcp_plan(request: Request, status: str = "", limit: int = 100):
    try:
        _session_or_service(request)
    except PermissionError:
        return _err("login chahiye", 401)
    items = outbound.list_items(status=status, limit=min(limit, 300))
    return {"ok": True, "items": items, "count": len(items)}


@router.post("/api/mcp/plan/ai")
async def mcp_plan_ai(request: Request):
    """rgt-mcp tools + KB se instruction wala plan banao."""
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)
    body = {}
    try:
        body = await request.json()
    except Exception:
        pass
    limit = int(body.get("limit") or 25)
    use_mcp = body.get("use_mcp", True)
    result = outbound_ai.generate(limit=min(max(limit, 1), 100), use_mcp=bool(use_mcp))
    return {"ok": True, **result}


@router.post("/api/mcp/plan/generate")
def mcp_plan_generate(request: Request):
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)
    result = outbound.generate(force=False)
    return {"ok": True, **result}


# ------------------------------------------------------------------ outbound
GUARD_LINE = (
    "पहले मैं आपके द्वारा दर्ज कराए गए शिकायत/क्वेरी का जवाब दे देता हूँ, "
    "फिर मैं आपकी आगे मदद करूँगा। थोड़ा धैर्य रखें — मैं आपकी सेवा में हर पल आपके साथ हूँ।"
)


def build_call_instruction(plan_text: str, customer_name: str = "") -> str:
    """Outbound call ka poora instruction — opening Samvaad ka, plan phir guard line."""
    plan = (plan_text or "").strip()
    lines = [
        "CALL TYPE: outbound follow-up.",
        "OPENING: apna set opening script hi boliye (jo Samvaad me configured hai). "
        "Usse badlein nahi, na hi uske pehle kuch jodein.",
    ]
    if plan:
        lines.append("PLAN (poora bolna hai, kram se):")
        lines.append(plan[:1200])
        lines.append("PLAN RULE: upar ka poora plan jaankari dene ke baad hi naya sawaal lein. "
                     "Beech me na tokein, na topic badlein.")
    else:
        lines.append("PLAN: plan attach nahi hai — pehle puchhein ki kis baare me baat karni hai, "
                     "phir jaankari dein.")
    lines.append(f"INTERRUPT RULE: agar caller beech me koi naya sawaal poochhe to yahi bolein — "
                 f"\"{GUARD_LINE}\" — aur plan ki baat poori karein.")
    lines.append("AFTER PLAN: plan poori hone ke baad naya query lein aur usi hisaab se madad karein.")
    if customer_name:
        lines.append(f"CALLER: {customer_name} ji se baat ho rahi hai.")
    return "\n".join(lines)


def build_prompt(customer: dict, topic: str, kb_text: str, instruction: str = "") -> str:
    """Call se pehle ka prompt — kya bolna, kya poochhna."""
    name = (customer.get("name") or "ji").strip()
    topic_label = analytics.query_label(topic)
    parts = [
        f"Namaste {name}, main {settings.agent_name} bol raha hoon {settings.org_name} se.",
        f"Baat ka vishay: {topic_label}.",
    ]
    if instruction:
        parts.append(f"Zaroori baat: {instruction}")
    if kb_text:
        parts.append(f"Jaankari: {kb_text[:300]}")
    outstanding = float(customer.get("outstanding") or 0)
    if outstanding > 0:
        parts.append(f"Pending ₹{outstanding:,.0f} ka zikr karein.")
    parts.append("Ant me agla step (rate / visit / deposit / payment) confirm karein.")
    return "\n".join(parts)


@router.post("/api/mcp/prompt")
async def mcp_prompt(request: Request):
    """Call plan attach nahi hai to prompt banao (AI/rule-based)."""
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)
    body = await request.json()
    item_id = body.get("item_id")
    phone = digits(body.get("phone") or "")
    instruction = (body.get("instruction") or "").strip()

    customer = {"name": "", "outstanding": 0}
    topic = "general"
    kb_text = ""
    if item_id:
        item = outbound.get_item(int(item_id))
        if not item:
            return _err("plan item nahi mila", 404)
        phone = digits(item.get("phone") or phone)
        customer = {"name": item.get("customer_name") or item.get("name") or "",
                    "outstanding": item.get("outstanding") or 0}
        topic = item.get("query_type") or "general"
        kb_text = item.get("answer_text") or ""
        if instruction:
            kb_text = ""
    if not phone:
        return _err("item_id ya phone chahiye")

    if not kb_text:
        rows = db.q("SELECT name, outstanding FROM customers WHERE phone LIKE ? LIMIT 1",
                    (f"%{phone[-10:]}",))
        if rows:
            customer = {"name": rows[0].get("name") or customer["name"],
                        "outstanding": rows[0].get("outstanding") or 0}
        text = instruction or analytics.query_label(topic)
        kb_text = kb.best_answer(text, topic)

    plan_text = build_prompt(customer, topic, kb_text, instruction)
    prompt = build_call_instruction(plan_text, customer.get("name") or "")
    return {"ok": True, "prompt": prompt, "plan": plan_text, "topic": topic,
            "customer": customer.get("name") or "", "phone": phone,
            "guard_line": GUARD_LINE}


@router.post("/api/mcp/lead-from-call/{call_id}")
def mcp_lead_from_call(request: Request, call_id: int):
    """Manual: ek call se lead banao aur admin app ko bhejo."""
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)
    rows = db.q("SELECT * FROM calls WHERE id = ?", (call_id,))
    if not rows:
        return _err("call nahi mili", 404)
    return {"ok": True, **leads_bridge.handle_call(rows[0])}


@router.post("/api/mcp/outbound")
async def mcp_outbound(request: Request):
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)

    body = await request.json()
    phone = digits(body.get("phone") or "")
    instruction = (body.get("instruction") or "").strip()
    item_id = body.get("item_id")

    if item_id:
        item = outbound.get_item(int(item_id))
        if not item:
            return _err("plan item nahi mila", 404)
        phone = digits(item.get("phone") or phone)
    if not phone:
        return _err("phone ya item_id chahiye")

    # Samvaad Instant Outbound ka asli shape (docs: /instant-outbound/create)
    app_config = {
        "app_id": settings.samvaad_app_id,
        "app_version": settings.samvaad_app_version,
        "connection_config": {
            "connection_id": settings.samvaad_connection_id,
            "agent_phone_number": settings.samvaad_agent_number,
        },
    }
    plan_text = ""
    customer_name = ""
    if item_id:
        item = outbound.get_item(int(item_id)) or {}
        plan_text = (item.get("answer_text") or "").strip()
        customer_name = (item.get("customer_name") or item.get("name") or "").strip()
    if instruction:
        plan_text = (plan_text + "\n" + instruction).strip() if plan_text else instruction
    if not plan_text:
        plan_text = build_prompt(
            {"name": customer_name, "outstanding": 0}, "general",
            kb.best_answer("mandi", "general"))

    # opening script Samvaad ka hi rahega — isliye initial_bot_message override nahi
    instruction = build_call_instruction(plan_text, customer_name)
    # Samvaad 422 deta hai agar agent ke andar variable defined na ho.
    # Isliye sirf tab bhejein jab SAMVAAD_AGENT_VARIABLE set ho.
    if settings.samvaad_agent_variable:
        app_config["agent_variables"] = {settings.samvaad_agent_variable: instruction}
    if settings.samvaad_use_overrides:
        app_config["app_overrides"] = {"initial_bot_message": plan_text[:300]}

    def e164(value: str) -> str:
        d = digits(value)
        return ("+" + d) if d and not d.startswith("+") else d

    app_config["connection_config"]["agent_phone_number"] = e164(
        app_config["connection_config"]["agent_phone_number"])

    payload = {
        "app_config": app_config,
        "user_config": {"user_phone_number": e164(phone)},
        "webhook_config": {
            "url": settings.samvaad_webhook_url or (
                settings.mcp_health_url.replace("/api/health", "") + "/samvaad/webhook"),
            "metadata": {"plan_item_id": item_id, "source": "rgt-call-manager",
                         "display_id": settings.outbound_caller_id,
                         "instruction": instruction[:800], "call_plan": plan_text[:800]},
        },
    }

    if settings.samvaad_dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "would_post": outbound_url(),
            "payload": payload,
            "note": "SAMVAAD_DRY_RUN=false karke live call jayegi",
        }

    code, text = _http("POST", outbound_url(), payload, headers=samvaad_headers(), timeout=25.0)
    if code not in (200, 201):
        # call nahi gayi — item ko 'calling' me mat chhodo, pending par wapas
        if item_id:
            stamp = db.now_iso()
            db.ex("UPDATE plan_items SET status = 'pending', outcome = ?, updated_at = ? "
                  "WHERE id = ? AND status IN ('pending', 'calling')",
                  (f"Samvaad {code}", stamp, int(item_id)))
        return _err(f"Samvaad ne {code} diya: {text[:400]}", 502)

    stamp = db.now_iso()
    call_uuid = ""
    try:
        data = json.loads(text)
        call_uuid = str(data.get("attempt_id") or data.get("call_id")
                        or data.get("id") or "")
    except Exception:
        pass

    db.ex(
        "INSERT INTO calls (call_uuid, direction, from_number, to_number, agent_name, "
        "status, query_type, started_at, plan_item_id, created_at, updated_at) "
        "VALUES (?, 'outbound', ?, ?, ?, 'initiated', 'general', ?, ?, ?, ?) "
        "ON CONFLICT (call_uuid) DO NOTHING",
        (call_uuid or f"out-{stamp}", settings.outbound_caller_id, phone,
         settings.agent_name, stamp, item_id, stamp, stamp),
    )
    call = _one("SELECT id FROM calls WHERE call_uuid = ?", (call_uuid or f"out-{stamp}",))
    if instruction and call:
        _save_instruction(call["id"], item_id, instruction)
    if item_id:
        db.ex("UPDATE plan_items SET status='calling', attempts=attempts+1, "
              "last_attempt_at=?, updated_at=? WHERE id=?", (stamp, stamp, item_id))

    return {"ok": True, "call_uuid": call_uuid, "call_id": call["id"] if call else None,
            "display_id": settings.outbound_caller_id}


# --------------------------------------------------------------- instruction
def _save_instruction(call_id: int, item_id, instruction: str) -> None:
    stamp = db.now_iso()
    db.ex(
        "INSERT INTO call_instructions (call_id, plan_item_id, instruction, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT (call_id) DO UPDATE SET instruction = EXCLUDED.instruction, updated_at = EXCLUDED.updated_at",
        (call_id, item_id, instruction[:2000], stamp, stamp),
    )


@router.post("/api/mcp/instruction")
async def mcp_instruction(request: Request):
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)
    body = await request.json()
    call_id = body.get("call_id")
    instruction = (body.get("instruction") or "").strip()
    if not call_id or not instruction:
        return _err("call_id aur instruction chahiye")
    _save_instruction(int(call_id), body.get("item_id"), instruction)

    # live update attempt — Samvaad call par instruction bhejne ki koshish
    live = {"attempted": False}
    if not settings.samvaad_dry_run and settings.samvaad_api_key:
        code, text = _http(
            "POST",
            outbound_url().replace("outbound-calls", "outbound-calls/instruction"),
            {"call_id": call_id, "instructions": instruction},
            headers=samvaad_headers(), timeout=15.0,
        )
        live = {"attempted": True, "status": code, "body": text[:200]}
    return {"ok": True, "saved": True, "live": live}


@router.get("/api/mcp/instruction/{call_id}")
def mcp_instruction_get(request: Request, call_id: int):
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)
    row = _one("SELECT instruction, updated_at FROM call_instructions WHERE call_id = ?", (call_id,))
    return {"ok": True, "instruction": row["instruction"] if row else "",
            "updated_at": row["updated_at"] if row else None}


# --------------------------------------------------------------------- calls
@router.get("/api/mcp/call/{call_id}")
def mcp_call_detail(request: Request, call_id: int):
    """Ek call ki poori detail — transcript, summary, recording, instruction."""
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)

    rows = db.q(
        "SELECT id, call_uuid, direction, from_number, to_number, status, query_type, "
        "duration, recording_url, summary, transcript, started_at, answered_at, ended_at, "
        "disposition FROM calls WHERE id = ?",
        (call_id,),
    )
    if not rows:
        return _err("call nahi mili", 404)
    call = rows[0]
    call["from"] = fmt_phone(call["from_number"])
    call["to"] = fmt_phone(call["to_number"])
    call["started_ist"] = db.to_ist(call["started_at"])
    call["query_label"] = analytics.query_label(call.get("query_type"))
    call["duration_label"] = db.fmt_duration(call.get("duration") or 0)

    instruction = db.q("SELECT instruction FROM call_instructions WHERE call_id = ?", (call_id,))
    call["instruction"] = instruction[0]["instruction"] if instruction else ""
    return {"ok": True, "call": call}


@router.get("/api/mcp/calls")
def mcp_calls(request: Request, direction: str = "", limit: int = 100):
    try:
        _session_or_service(request)
    except PermissionError:
        return _err("login chahiye", 401)
    sql = ("SELECT id, call_uuid, direction, from_number, to_number, status, query_type, "
           "duration, recording_url, started_at FROM calls")
    params: list = []
    if direction in ("inbound", "outbound"):
        sql += " WHERE direction = ?"
        params.append(direction)
    sql += " ORDER BY started_at DESC LIMIT ?"
    params.append(min(limit, 300))
    rows = db.q(sql, tuple(params))
    return {"ok": True, "items": rows, "count": len(rows), "display_id": settings.outbound_caller_id}
