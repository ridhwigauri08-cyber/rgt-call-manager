"""Live call console — chal rahi call ka log + live instruction.

Endpoints:
    GET  /api/mcp/live                     chal rahi calls (transcript tail ke saath)
    GET  /api/mcp/live/{call_id}           ek call ki live detail
    POST /api/mcp/live/{call_id}/instruction   live instruction save (+ Samvaad push try)
    GET  /api/mcp/live/{call_id}/instruction   Shubh (agent) isse poll karta hai
    POST /api/mcp/live/{call_id}/suggest   call log se AI/rule-based instruction
    GET  /api/mcp/plan/{item_id}           plan item detail
    PATCH /api/mcp/plan/{item_id}          plan item edit
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import analytics, auth, db, kb, outbound
from .config import settings

router = APIRouter()

LIVE_STATUSES = ("ringing", "initiated", "in_progress", "answered", "calling")
TAIL_LINES = 14


def _session(request: Request) -> dict:
    data = auth.read_session(request.cookies.get(auth.COOKIE_NAME))
    if not data:
        raise PermissionError("login chahiye")
    return data


def _session_or_service(request: Request) -> dict:
    """Console ka session cookie YA service token (rgt-mcp ke liye)."""
    data = auth.read_session(request.cookies.get(auth.COOKIE_NAME))
    if data:
        return data
    token = (request.headers.get("x-sync-token") or request.query_params.get("token") or "").strip()
    if settings.sync_secret and token == settings.sync_secret:
        return {"username": "rgt-mcp", "role": "service"}
    raise PermissionError("login chahiye")


def _err(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"ok": False, "error": message}, status_code=status)


def _tail(transcript: str | None, lines: int = TAIL_LINES) -> list[str]:
    text = (transcript or "").strip()
    if not text:
        return []
    rows = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return rows[-lines:]


def _instruction_for(call_id: int) -> str:
    rows = db.q("SELECT instruction FROM call_instructions WHERE call_id = ?", (call_id,))
    return rows[0]["instruction"] if rows else ""


def _live_call(call: dict) -> dict:
    call_id = call["id"]
    return {
        "id": call_id,
        "direction": call.get("direction"),
        "from": call.get("from_number"),
        "to": call.get("to_number"),
        "status": call.get("status"),
        "query_type": call.get("query_type"),
        "query_label": analytics.query_label(call.get("query_type")),
        "started_at": call.get("started_at"),
        "started_ist": db.to_ist(call.get("started_at")),
        "duration": call.get("duration") or 0,
        "transcript_tail": _tail(call.get("transcript")),
        "instruction": _instruction_for(call_id),
        "recording_url": call.get("recording_url") or "",
    }


# ------------------------------------------------------------------ live list
@router.get("/api/mcp/live")
def live_list(request: Request):
    try:
        _session_or_service(request)
    except PermissionError:
        return _err("login chahiye", 401)

    marks = ",".join("?" for _ in LIVE_STATUSES)
    rows = db.q(
        "SELECT * FROM calls WHERE status IN (" + marks + ") "
        "ORDER BY started_at DESC LIMIT 25",
        LIVE_STATUSES,
    )
    return {"ok": True, "count": len(rows), "calls": [_live_call(r) for r in rows]}


@router.get("/api/mcp/live/{call_id}")
def live_detail(request: Request, call_id: int):
    try:
        _session_or_service(request)
    except PermissionError:
        return _err("login chahiye", 401)
    rows = db.q("SELECT * FROM calls WHERE id = ?", (call_id,))
    if not rows:
        return _err("call nahi mili", 404)
    return {"ok": True, "call": _live_call(rows[0])}


# -------------------------------------------------------------- instruction
def _save_instruction(call_id: int, text: str, source: str = "live") -> None:
    stamp = db.now_iso()
    db.ex(
        "INSERT INTO call_instructions (call_id, plan_item_id, instruction, created_at, updated_at) "
        "VALUES (?, NULL, ?, ?, ?) "
        "ON CONFLICT (call_id) DO UPDATE SET instruction = EXCLUDED.instruction, "
        "updated_at = EXCLUDED.updated_at",
        (call_id, text[:2000], stamp, stamp),
    )
    db.ex(
        "INSERT INTO call_events (call_uuid, event, payload, created_at) "
        "SELECT call_uuid, 'live_instruction', ?, ? FROM calls WHERE id = ?",
        (json.dumps({"instruction": text[:800], "source": source}, ensure_ascii=False),
         stamp, call_id),
    )


@router.post("/api/mcp/live/{call_id}/instruction")
async def live_set_instruction(request: Request, call_id: int):
    try:
        _session_or_service(request)
    except PermissionError:
        return _err("login chahiye", 401)
    body = await request.json()
    text = (body.get("instruction") or "").strip()
    if not text:
        return _err("instruction khaali hai")
    _save_instruction(call_id, text, source="console")
    return {"ok": True, "call_id": call_id, "instruction": text,
            "note": "Shubh ise /api/mcp/live/{id}/instruction se poll kar sakta hai"}


@router.get("/api/mcp/live/{call_id}/instruction")
def live_get_instruction(call_id: int, request: Request):
    """Agent (Shubh) call ke dauraan isse latest instruction padhta hai.

    Phase 2C (CM-R9): pehle ye bina auth ka tha — koi bhi call_id ghumakar instruction
    (customer ka naam, bakaya) padh sakta tha. Ab session ya service token chahiye.
    """
    try:
        _session_or_service(request)
    except PermissionError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=401)
    return {"ok": True, "call_id": call_id, "instruction": _instruction_for(call_id)}


@router.get("/api/mcp/agent/instruction")
def live_lookup_instruction(request: Request, call_id: int = 0, call_uuid: str = "",
                            interaction_id: str = ""):
    """Shubh (Samvaad agent) ke HTTP tool ke liye — call_id ya call_uuid se instruction.

    Phase 2C (CM-R9): ab auth chahiye — session cookie YA service token
    (`?token=<SYNC_SECRET>` / `x-sync-token`). Agent ki config me wahi token daalna hoga.

    Query: ?call_uuid=sarvam-xxxx  (agent ke paas interaction_id hota hai)
           ?call_id=123
    """
    try:
        _session_or_service(request)
    except PermissionError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=401)
    row = None
    if call_id:
        rows = db.q("SELECT id FROM calls WHERE id = ?", (call_id,))
        row = rows[0] if rows else None
    elif call_uuid:
        rows = db.q("SELECT id FROM calls WHERE call_uuid = ?", (call_uuid,))
        row = rows[0] if rows else None
    elif interaction_id:
        for candidate in (f"sarvam-{interaction_id}", interaction_id):
            rows = db.q("SELECT id FROM calls WHERE call_uuid = ?", (candidate,))
            if rows:
                row = rows[0]
                break

    if not row:
        return {"ok": False, "instruction": "", "note": "call nahi mili"}

    text = _instruction_for(row["id"])
    return {
        "ok": True,
        "call_id": row["id"],
        "instruction": text,
        "speak": text or "Abhi koi naya instruction nahi hai.",
    }


@router.post("/api/mcp/live/{call_id}/suggest")
async def live_suggest(request: Request, call_id: int):
    """Call log se AI/rule-based instruction banao."""
    try:
        _session_or_service(request)
    except PermissionError:
        return _err("login chahiye", 401)
    rows = db.q("SELECT * FROM calls WHERE id = ?", (call_id,))
    if not rows:
        return _err("call nahi mili", 404)
    call = rows[0]

    body = {}
    try:
        body = await request.json()
    except Exception:
        pass
    plan_text = (body.get("plan") or "").strip()

    text = analytics.call_text(call)
    query_type = call.get("query_type") or "general"
    kb_answer = kb.best_answer(text, query_type)
    tail = _tail(call.get("transcript"), 6)

    lines = ["CALL LOG KE HISaAB SE INSTRUCTION:"]
    if tail:
        lines.append("Ab tak ki baat:")
        lines.extend("  " + row[:160] for row in tail)
    lines.append(f"Topic: {analytics.query_label(query_type)}")
    if plan_text:
        lines.append("Plan: " + plan_text[:300])
    if kb_answer:
        lines.append("Jawab ka data: " + kb_answer[:300])
    else:
        lines.append("Data nahi mila — caller se detail poochh kar note karein.")
    lines.append("Aage kya karein: topic confirm karein, agla step (rate / visit / deposit / payment) poochhein.")
    suggestion = "\n".join(lines)

    return {"ok": True, "call_id": call_id, "suggestion": suggestion,
            "query_type": query_type, "kb_answer": kb_answer}


# ------------------------------------------------------------------ plan edit
@router.get("/api/mcp/plan/{item_id}")
def plan_get(request: Request, item_id: int):
    try:
        _session_or_service(request)
    except PermissionError:
        return _err("login chahiye", 401)
    item = outbound.get_item(item_id)
    if not item:
        return _err("plan item nahi mila", 404)
    return {"ok": True, "item": item}


@router.patch("/api/mcp/plan/{item_id}")
async def plan_patch(request: Request, item_id: int):
    try:
        _session_or_service(request)
    except PermissionError:
        return _err("login chahiye", 401)
    item = outbound.get_item(item_id)
    if not item:
        return _err("plan item nahi mila", 404)

    body = await request.json()
    fields: dict = {}
    for key in ("name", "phone", "query_type", "priority", "answer_text", "script", "status", "reason"):
        if key in body and body[key] not in (None, ""):
            fields[key] = body[key]

    if "status" in fields and fields["status"] not in outbound.PLAN_STATUSES:
        return _err("galat status")
    if "phone" in fields:
        from .config import digits
        fields["phone"] = digits(fields["phone"])
    if "priority" in fields:
        try:
            fields["priority"] = int(fields["priority"])
        except (TypeError, ValueError):
            return _err("priority number chahiye")

    if fields:
        stamp = db.now_iso()
        sets = ", ".join(f"{k} = ?" for k in fields)
        db.ex(f"UPDATE plan_items SET {sets}, updated_at = ? WHERE id = ?",
              tuple(fields.values()) + (stamp, item_id))

    return {"ok": True, "item": outbound.get_item(item_id)}
