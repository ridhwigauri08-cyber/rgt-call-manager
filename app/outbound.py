"""Outbound calling plan: build follow-up list, answer each query from the
knowledge base, write the call script and place the call through Vobiz.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import analytics, db, kb, vobiz
from .config import digits, fmt_phone, settings
from .db import agent_numbers

PLAN_STATUSES = {
    "pending": "Pending",
    "calling": "Calling",
    "called": "Called",
    "callback": "Callback later",
    "answered": "Query answered",
    "converted": "Converted",
    "not_interested": "Not interested",
    "unreachable": "Unreachable",
}

OPEN_STATUSES = ("pending", "callback", "no_answer", "calling")


def _priority(customer: dict, call: dict | None) -> tuple[int, str]:
    score = 40
    reasons: list[str] = []
    if call:
        if call.get("status") in {"missed", "no_answer", "failed"}:
            score += 30
            reasons.append("call miss hua tha")
        if (call.get("intent_score") or 0) >= 70:
            score += 15
            reasons.append("high intent")
        if (call.get("query_type") or "general") in analytics.HIGH_INTENT:
            score += 10
            reasons.append(analytics.query_label(call.get("query_type")))
    if (customer.get("call_count") or 0) >= 2:
        score += 10
        reasons.append("repeat caller")
    if (customer.get("outstanding") or 0) > 0:
        score += 5
        reasons.append("khatabook me balance pending")
    return min(score, 100), ", ".join(reasons) or "follow-up"


def _origin(last_call: dict | None) -> str:
    """forwarded = 8310433838 se aayi call, direct = Shubh ke number par, app = enquiry form."""
    if not last_call:
        return "app"
    called = digits(last_call.get("to_number") or "")
    if called and called == settings.main_number:
        return "forwarded"
    if called and called in agent_numbers():
        return "direct"
    return "forwarded"


def build_script(customer: dict, query_type: str, answer: str) -> str:
    name = (customer.get("name") or "").strip() or "ji"
    next_step = analytics.next_step_for(query_type)
    answer_line = answer or (
        "Aapne humein call kiya tha — kripya batayein aap kis baare me jaankari chahte hain, "
        "main usi hisaab se madad karunga."
    )
    return (
        f"Namaste {name}, main {settings.agent_name} bol raha hoon {settings.org_name} se.\n"
        f"Aapne {fmt_phone(settings.main_number)} par call kiya tha — "
        f"aapki query thi: {analytics.query_label(query_type)}.\n"
        f"{answer_line}\n"
        f"Kya main aapko {next_step} ke baare mein bata sakta hoon?\n"
        f"Dhanyavaad, {settings.org_name}."
    )


def generate(force: bool = False) -> dict:
    """Create plan items for every caller who still needs a follow-up."""
    customers = db.q("SELECT * FROM customers ORDER BY COALESCE(last_call_at, '') DESC")
    created = skipped = 0
    for customer in customers:
        phone = customer["phone"]
        if not phone:
            continue
        existing = db.q1(
            "SELECT * FROM plan_items WHERE phone = ? AND status IN "
            "('pending', 'callback', 'no_answer', 'calling')",
            (phone,),
        )
        last_call = db.q1(
            "SELECT * FROM calls WHERE (from_number = ? OR to_number = ?) "
            "ORDER BY started_at DESC LIMIT 1",
            (phone, phone),
        )
        if not last_call:
            continue
        if (last_call.get("disposition") or "") in {"Booking done", "Not interested", "Wrong number"}:
            skipped += 1
            continue
        if last_call.get("direction") == "outbound" and (last_call.get("status") == "answered"):
            skipped += 1
            continue

        query_type = last_call.get("query_type") or customer.get("last_query_type") or "general"
        text = analytics.call_text(last_call)
        answer = kb.best_answer(text, query_type)
        priority, reason = _priority(customer, last_call)
        stamp = db.now_iso()
        if existing:
            db.ex(
                "UPDATE plan_items SET priority = ?, reason = ?, query_type = ?, "
                "answer_text = ?, script = ?, origin = ?, updated_at = ? WHERE id = ?",
                (priority, reason, query_type, answer,
                 build_script(customer, query_type, answer), _origin(last_call), stamp,
                 existing["id"]),
            )
        else:
            db.ex(
                "INSERT INTO plan_items (customer_id, phone, name, priority, reason, "
                "query_type, answer_text, script, origin, status, assigned_to, attempts, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, 0, ?, ?)",
                (customer["id"], phone, customer.get("name"), priority, reason, query_type,
                 answer, build_script(customer, query_type, answer), _origin(last_call),
                 settings.agent_name, stamp, stamp),
            )
        created += 1
    return {"created": created, "skipped": skipped}


def ensure_for_phone(phone: str) -> int | None:
    """Create or refresh a single follow-up item (missed call ya app enquiry)."""
    phone = digits(phone)
    if not phone:
        return None
    customer = db.get_customer(phone) or db.upsert_customer(phone, source="call")
    if not customer:
        return None
    last_call = db.q1(
        "SELECT * FROM calls WHERE (from_number = ? OR to_number = ?) "
        "ORDER BY started_at DESC LIMIT 1",
        (phone, phone),
    )
    enquiry = db.q1(
        "SELECT * FROM enquiries WHERE phone = ? ORDER BY id DESC LIMIT 1", (phone,)
    )

    if last_call:
        query_type = last_call.get("query_type") or customer.get("last_query_type") or "general"
        text = analytics.call_text(last_call)
        origin = _origin(last_call)
    elif enquiry:
        query_type = enquiry.get("query_type") or "general"
        text = enquiry.get("query_text") or ""
        origin = "app"
    else:
        return None

    answer = (enquiry or {}).get("answer_text") or kb.best_answer(text, query_type)
    priority, reason = _priority(customer, last_call)
    if origin == "app":
        priority = max(priority, 60)
        reason = "app enquiry ka jawab dena hai"
    script = build_script(customer, query_type, answer)
    stamp = db.now_iso()
    existing = db.q1(
        "SELECT * FROM plan_items WHERE phone = ? AND status IN "
        "('pending', 'callback', 'no_answer', 'calling')",
        (phone,),
    )
    if existing:
        db.ex(
            "UPDATE plan_items SET priority = ?, reason = ?, query_type = ?, "
            "answer_text = ?, script = ?, origin = ?, updated_at = ? WHERE id = ?",
            (priority, reason, query_type, answer, script, origin, stamp, existing["id"]),
        )
        return existing["id"]
    return db.ex(
        "INSERT INTO plan_items (customer_id, phone, name, priority, reason, query_type, "
        "answer_text, script, origin, status, assigned_to, attempts, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, 0, ?, ?)",
        (customer["id"], phone, customer.get("name"), priority, reason, query_type,
         answer, script, origin, settings.agent_name, stamp, stamp),
    )


def list_items(status: str = "", limit: int = 300) -> list[dict]:
    try:
        reset_stale()
    except Exception:
        pass
    sql = (
        "SELECT p.*, c.name AS customer_name, c.outstanding, c.call_count, "
        "c.last_call_at FROM plan_items p LEFT JOIN customers c ON c.id = p.customer_id"
    )
    params: tuple = ()
    if status:
        sql += " WHERE p.status = ?"
        params = (status,)
    sql += " ORDER BY p.priority DESC, p.created_at DESC LIMIT ?"
    return db.q(sql, params + (limit,))


def get_item(item_id: int) -> dict | None:
    return db.q1("SELECT * FROM plan_items WHERE id = ?", (item_id,))


def update_status(item_id: int, status: str, outcome: str = "") -> None:
    fields = {"status": status, "updated_at": db.now_iso()}
    if outcome:
        fields["outcome"] = outcome
    sets = ", ".join(f"{k} = ?" for k in fields)
    db.ex(f"UPDATE plan_items SET {sets} WHERE id = ?", tuple(fields.values()) + (item_id,))


def call_now(item_id: int) -> dict:
    """Agent-first click-to-call: ring Shubh, then bridge the customer."""
    item = get_item(item_id)
    if not item:
        raise ValueError("Plan item nahi mila")
    agents = db.agent_numbers()
    if not agents:
        raise vobiz.VobizError(
            "Koi agent number set nahi hai — Settings me Shubh ka number daalein."
        )
    agent = agents[0]
    # Vobiz se call hamesha 8310433838 caller ID se jati hai (owned number hona zaroori).
    # "direct" origin wale items ke liye UI Shubh ko tel: link deta hai.
    answer_url = vobiz.webhook_url("/vobiz/outbound-answer", plan_id=item_id)
    hangup_url = vobiz.webhook_url("/vobiz/hangup", plan_id=item_id)
    result = vobiz.make_call(
        to=agent,
        answer_url=answer_url,
        hangup_url=hangup_url,
        ring_timeout=45,
        time_limit=settings.max_call_seconds,
        caller_name=settings.org_name[:50],
    )
    call_uuid = result.get("request_uuid") or result.get("call_uuid") or ""
    stamp = db.now_iso()
    if call_uuid:
        db.ex(
            "INSERT INTO calls (call_uuid, direction, from_number, to_number, "
            "agent_name, agent_number, status, query_type, started_at, plan_item_id, "
            "created_at, updated_at) VALUES (?, 'outbound', ?, ?, ?, ?, 'ringing', ?, ?, ?, ?, ?) "
            "ON CONFLICT (call_uuid) DO NOTHING",
            (call_uuid, agent, item["phone"], settings.agent_name, agent,
             item.get("query_type") or "general", stamp, item_id, stamp, stamp),
        )
        call_row = db.call_by_uuid(call_uuid)
        call_id = call_row["id"] if call_row else None
    else:
        call_id = None
    db.ex(
        "UPDATE plan_items SET status = 'calling', attempts = attempts + 1, "
        "last_attempt_at = ?, call_id = COALESCE(?, call_id), updated_at = ? WHERE id = ?",
        (stamp, call_id, stamp, item_id),
    )
    return {"call_uuid": call_uuid, "agent": agent, "customer": item["phone"],
            "api_id": result.get("api_id")}


STALE_MINUTES = 30


def reset_stale() -> int:
    """'calling' me atke items (call fail/na ho) wapas no_answer — warna pending me hamesha ginte hain."""
    from datetime import datetime, timedelta, timezone

    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=STALE_MINUTES)).isoformat(timespec="seconds")
    rows = db.q(
        "SELECT id FROM plan_items WHERE status = 'calling' "
        "AND COALESCE(last_attempt_at, updated_at, created_at) < ?",
        (cutoff,),
    )
    stamp = db.now_iso()
    for row in rows:
        db.ex("UPDATE plan_items SET status = 'no_answer', outcome = "
              "COALESCE(outcome, 'call fail / timeout'), updated_at = ? WHERE id = ?",
              (stamp, row["id"]))
    return len(rows)


def stats() -> dict:
    try:
        reset_stale()
    except Exception:
        pass
    rows = db.q("SELECT status, COUNT(*) AS n FROM plan_items GROUP BY status")
    counts = {r["status"]: r["n"] for r in rows}
    return {
        "counts": counts,
        "total": sum(counts.values()),
        "open": sum(counts.get(s, 0) for s in OPEN_STATUSES),
    }
