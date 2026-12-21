"""AI-assisted outbound plan — rgt-mcp tools + KB + call history se.

Har candidate ke liye:
    - topic (rate / payment / timing / documents ...) call history se
    - rgt-mcp tools se data (get_rate, get_info, get_farmer) — fail ho to KB
    - "instruction" (Shubh ke liye: kya bolna, kya poochhna)
    - "script" (call shuru karne wali line)
    - plan_items me save (origin = 'ai')

Endpoint: POST /api/mcp/plan/ai
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from . import analytics, db, kb, outbound
from .config import settings

# analytics.QUERY_TYPES ke asli keys: price, availability, location, documents,
# payment, booking, complaint, callback, general
TOPIC_TOOL = {
    "price": ("get_rate", {"crop": ""}),
    "payment": ("get_info", {"topic": "payment"}),
    "location": ("get_info", {"topic": "address"}),
    "documents": ("get_info", {"topic": "documents"}),
    "availability": ("get_info", {"topic": "timing"}),
    "booking": ("get_info", {"topic": "deposit"}),
    "general": ("get_info", {"topic": "timing"}),
}

# purane / doosre naam se aane wale topic ko sahi key par le aao
ALIAS = {
    "rate": "price", "rate_enquiry": "price", "price_enquiry": "price",
    "quality": "price", "weighment": "price", "jhaari": "price",
    "timing": "availability", "deposit": "booking", "godown": "booking",
    "account": "payment", "balance": "payment", "receipt": "payment",
    "address": "location", "visit": "location",
}


def norm_topic(query_type: str | None) -> str:
    key = (query_type or "general").strip().lower()
    key = ALIAS.get(key, key)
    return key if key in TOPIC_TOOL else "general"


def mcp_base() -> str:
    """rgt-mcp ka base URL (health URL se /api/health hata kar)."""
    url = (settings.mcp_health_url or "").strip()
    return url.replace("/api/health", "").rstrip("/")


def _rpc(url: str, payload: dict, session: str = "") -> tuple[dict, str]:
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST")
    request.add_header("Content-Type", "application/json")
    request.add_header("Accept", "application/json, text/event-stream")
    if session:
        request.add_header("Mcp-Session-Id", session)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = response.read().decode("utf-8", "replace")
            session = response.headers.get("mcp-session-id", session) or session
    except urllib.error.HTTPError as exc:
        return {}, f"http {exc.code}"
    except Exception as exc:
        return {}, repr(exc)[:120]

    for line in body.splitlines():
        if line.startswith("data:"):
            try:
                return json.loads(line[5:].strip()), ""
            except json.JSONDecodeError:
                continue
    try:
        return json.loads(body), ""
    except json.JSONDecodeError:
        return {}, "non-json response"


def mcp_tool(name: str, arguments: dict) -> tuple[str, str]:
    """rgt-mcp se ek tool ka text result. (text, note)"""
    base = mcp_base()
    if not base:
        return "", "MCP url set nahi"
    url = base + "/mcp"
    init, note = _rpc(url, {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                   "clientInfo": {"name": "rgt-call-manager", "version": "1.0"}},
    })
    if note:
        return "", f"mcp init: {note}"
    session = init.get("result", {}).get("sessionId", "") if isinstance(init, dict) else ""
    result, note = _rpc(url, {
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }, session=session)
    if note:
        return "", f"mcp call: {note}"
    content = (result.get("result") or {}).get("content") or []
    for item in content:
        if item.get("type") == "text":
            return str(item.get("text") or ""), ""
    return "", "mcp: khaali result"


def _candidates(limit: int) -> list[dict]:
    rows = db.q(
        "SELECT c.* FROM customers c "
        "WHERE COALESCE(c.phone, '') <> '' "
        "ORDER BY COALESCE(c.last_call_at, c.created_at) DESC LIMIT ?",
        (limit,),
    )
    out = []
    for row in rows:
        existing = db.q(
            "SELECT id FROM plan_items WHERE phone = ? AND status IN "
            "('pending', 'callback', 'no_answer', 'calling', 'called') LIMIT 1",
            (row["phone"],),
        )
        last = db.q(
            "SELECT * FROM calls WHERE from_number = ? OR to_number = ? "
            "ORDER BY started_at DESC LIMIT 1",
            (row["phone"], row["phone"]),
        )
        out.append({"customer": row, "existing": existing[0] if existing else None,
                    "last_call": last[0] if last else None})
    return out


def build_instruction(customer: dict, query_type: str, mcp_text: str,
                      kb_text: str, last_call: dict | None) -> str:
    name = (customer.get("name") or "").strip()
    if not name:
        tail = "".join(ch for ch in str(customer.get("phone") or "") if ch.isdigit())[-4:]
        name = f"ji ({tail})" if tail else "ji"
    topic = analytics.query_label(query_type)
    lines = [
        f"Call ka maksad: {topic} ke baare me baat karna ({name} se).",
    ]
    if last_call:
        when = str(last_call.get("started_at") or "")[:10]
        lines.append(f"Pichhli baat: {when} — {last_call.get('status') or 'call'}.")
    data = (mcp_text or kb_text or "").strip()
    if data:
        lines.append("Baat karne ka data: " + data[:400])
    else:
        lines.append("Data nahi mila — pehle poochh kar note karein, phir batayein.")
    outstanding = float(customer.get("outstanding") or 0)
    if outstanding > 0:
        lines.append(f"Pending ₹{outstanding:,.0f} — payment ka zikr zaroor karein.")
    lines.append("Call ke ant me: agla step (visit / deposit / payment) confirm karein.")
    return "\n".join(lines)


def generate(limit: int = 25, use_mcp: bool = True) -> dict:
    created = updated = 0
    mcp_ok = 0
    notes: list[str] = []

    for row in _candidates(limit):
        customer = row["customer"]
        last_call = row["last_call"]
        if not last_call:
            continue
        if (last_call.get("disposition") or "") in {"Booking done", "Not interested", "Wrong number"}:
            continue

        query_type = norm_topic(last_call.get("query_type")
                                or customer.get("last_query_type")
                                or "general")
        text = analytics.call_text(last_call)

        mcp_text, mcp_note = "", ""
        if use_mcp:
            tool = TOPIC_TOOL.get(query_type)
            if tool:
                name, args = tool
                mcp_text, mcp_note = mcp_tool(name, dict(args))
                if mcp_text:
                    mcp_ok += 1
                elif mcp_note and len(notes) < 3:
                    notes.append(f"{name}: {mcp_note}")

        kb_text = kb.best_answer(text, query_type)
        instruction = build_instruction(customer, query_type, mcp_text, kb_text, last_call)
        script = outbound.build_script(customer, query_type, mcp_text or kb_text)
        priority, reason = outbound._priority(customer, last_call)
        stamp = db.now_iso()

        if row["existing"]:
            db.ex(
                "UPDATE plan_items SET priority = ?, reason = ?, query_type = ?, "
                "answer_text = ?, script = ?, origin = 'ai', updated_at = ? WHERE id = ?",
                (priority, reason, query_type, instruction, script, stamp, row["existing"]["id"]),
            )
            updated += 1
        else:
            db.ex(
                "INSERT INTO plan_items (customer_id, phone, name, priority, reason, query_type, "
                "answer_text, script, origin, status, assigned_to, attempts, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ai', 'pending', ?, 0, ?, ?)",
                (customer["id"], customer["phone"], customer.get("name"), priority, reason,
                 query_type, instruction, script, settings.agent_name, stamp, stamp),
            )
            created += 1

    return {"created": created, "updated": updated, "mcp_used": mcp_ok,
            "notes": notes, "limit": limit}
