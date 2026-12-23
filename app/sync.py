"""Real-time sync between Kisan app, Admin app, Khatabook and this app.

Call manager is the hub:
  * Kisan app / Admin app deposit an enquiry  -> POST /sync/enquiry
  * Khatabook pushes party + balance rows    -> POST /sync/ledger
  * Admin app pushes plot/rate rows          -> POST /sync/catalog
Every inbound event is idempotent (source + external_id), answered from
whichever app holds the data, and results are pushed back through an outbox
with retries, so nothing is lost when another app is down.
"""
from __future__ import annotations

import hashlib
import hmac
import json

import httpx
import psycopg
from fastapi import HTTPException, Request

from . import analytics, db, kb, outbound
from .config import digits, settings

SOURCES = {
    "kisan_app": "Kisan App",
    "admin_app": "RGT Admin App",
    "khatabook": "Khatabook",
    "call_app": "Call Management App",
    "manual": "Manual",
}
TARGETS = ("kisan_app", "admin_app", "khatabook")


# --------------------------------------------------------------------------
# auth
# --------------------------------------------------------------------------

def check_auth(request: Request, body: bytes) -> None:
    """Teen tareeke se auth — jo bhi app ho, chal jaye.

    1. HMAC:  X-RGT-Signature: hex(HMAC_SHA256(body, SYNC_SECRET))
    2. Query: ?token=... ya ?key=...   (Sarvam / simple integrations)
    3. Header: X-Khatabook-Key (Khatabook bridge), X-Api-Key, X-Sync-Token
    """
    secret = settings.sync_secret
    service_keys = [k for k in settings.khatabook_keys if k]

    signature = request.headers.get("x-rgt-signature", "")
    if secret and signature:
        expected = hmac.new(secret.encode(), body or b"", hashlib.sha256).hexdigest()
        if hmac.compare_digest(signature, expected):
            return

    for param in ("token", "key"):
        given = request.query_params.get(param, "")
        if not given:
            continue
        if secret and hmac.compare_digest(given, secret):
            return
        if any(hmac.compare_digest(given, key) for key in service_keys):
            return

    for header_name in ("x-khatabook-key", "x-api-key", "x-sync-token"):
        given = request.headers.get(header_name, "")
        if not given:
            continue
        if secret and hmac.compare_digest(given, secret):
            return
        if any(hmac.compare_digest(given, key) for key in service_keys):
            return

    if not secret and not service_keys:
        # Phase 0: pehle yahan `return` tha (dev mode) — yaani secret set na hone
        # par /sync/enquiry, /sync/ledger, /sync/catalog aur /voice/sarvam bina
        # auth ke khule the. Ab fail closed: 503, taaki deploy me kami turant dikhe.
        raise HTTPException(
            status_code=503,
            detail="sync secret set nahi hai (SYNC_SECRET ya KHATABOOK_KEY)",
        )
    raise HTTPException(status_code=401, detail="invalid sync signature")


# --------------------------------------------------------------------------
# idempotency + outbox
# --------------------------------------------------------------------------

def record_event(source: str, kind: str, external_id: str, payload: dict) -> bool:
    """Store the event once. Returns False when it is a repeat."""
    if not external_id:
        return True
    try:
        db.ex(
            "INSERT INTO sync_events (source, kind, external_id, status, payload, received_at) "
            "VALUES (?, ?, ?, 'received', ?, ?)",
            (source, kind, external_id, json.dumps(payload, ensure_ascii=False)[:20000],
             db.now_iso()),
        )
        return True
    except psycopg.errors.UniqueViolation:
        return False


def queue_outbox(target: str, event: str, payload: dict) -> int:
    return db.ex(
        "INSERT INTO outbox (target, event, payload, status, attempts, created_at, updated_at) "
        "VALUES (?, ?, ?, 'pending', 0, ?, ?)",
        (target, event, json.dumps(payload, ensure_ascii=False), db.now_iso(), db.now_iso()),
    )


def _post(url: str, payload: dict, token: str = "") -> None:
    headers = {"Content-Type": "application/json"}
    if token:
        body = json.dumps(payload).encode()
        headers["X-RGT-Signature"] = hmac.new(
            settings.sync_secret.encode(), body, hashlib.sha256
        ).hexdigest()
        headers["X-Sync-Token"] = token
    with httpx.Client(timeout=15) as client:
        response = client.post(url, json=payload, headers=headers)
    if response.status_code >= 400:
        raise RuntimeError(f"{response.status_code}: {response.text[:200]}")


def flush_outbox(limit: int = 25) -> dict:
    """Push queued events to the other apps. Safe to call from cron."""
    rows = db.q(
        "SELECT * FROM outbox WHERE status = 'pending' ORDER BY id LIMIT ?", (limit,)
    )
    sent = failed = skipped = 0
    for row in rows:
        connector = get_connector(row["target"])
        if not connector or not connector.get("base_url") or not connector.get("active"):
            skipped += 1
            continue
        try:
            _post(connector["base_url"].rstrip("/") + "/sync/event",
                  {"event": row["event"], "payload": json.loads(row["payload"] or "{}"),
                   "from": "call_manager"},
                  connector.get("token") or "")
        except Exception as exc:  # network/HTTP — keep it for the next run
            db.ex(
                "UPDATE outbox SET attempts = attempts + 1, last_error = ?, "
                "status = CASE WHEN attempts >= 9 THEN 'failed' ELSE 'pending' END, "
                "updated_at = ? WHERE id = ?",
                (str(exc)[:400], db.now_iso(), row["id"]),
            )
            failed += 1
        else:
            db.ex(
                "UPDATE outbox SET status = 'sent', attempts = attempts + 1, updated_at = ? "
                "WHERE id = ?",
                (db.now_iso(), row["id"]),
            )
            sent += 1
    return {"sent": sent, "failed": failed, "skipped": skipped, "queued": len(rows)}


def get_connector(name: str) -> dict | None:
    return db.q1("SELECT * FROM connectors WHERE name = ?", (name,))


def save_connector(name: str, base_url: str, token: str, active: bool = True) -> None:
    db.ex(
        "INSERT INTO connectors (name, base_url, token, active, last_sync_at) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT(name) DO UPDATE SET base_url = excluded.base_url, "
        "token = excluded.token, active = excluded.active",
        (name, base_url.strip(), token.strip(), 1 if active else 0, db.now_iso()),
    )


# --------------------------------------------------------------------------
# answer engine
# --------------------------------------------------------------------------

def answer_for(text: str, query_type: str, phone: str = "") -> tuple[str, str]:
    """Answer from Khatabook balance, then admin app / KB entries.

    Returns (answer, source). Empty answer means the query stays open.
    """
    customer = db.get_customer(phone) if phone else None
    if query_type == "payment" and customer and (customer.get("outstanding") or 0) > 0:
        amount = customer["outstanding"]
        return (
            f"Aapke khatabook me ₹{amount:,.0f} balance pending hai. Payment plan aur "
            f"receipt office se confirm kar denge.",
            "khatabook",
        )
    hits = kb.match(text, query_type, limit=1)
    if hits:
        entry = hits[0]
        return (entry.get("answer") or "").strip(), entry.get("source") or "kb"
    return "", ""


# --------------------------------------------------------------------------
# ingest
# --------------------------------------------------------------------------

INTENT_MAP = {
    "RATE": "price", "PRICE": "price", "SELL": "price", "BUY": "price",
    "PAYMENT": "payment", "PAY": "payment", "PAISA": "payment", "EMI": "payment",
    "DOCUMENT": "documents", "REGISTRY": "documents", "PAPER": "documents",
    "BOOKING": "booking", "BOOK": "booking",
    "VISIT": "location", "SITE": "location", "LOCATION": "location",
    "COMPLAINT": "complaint", "SHIKAYAT": "complaint",
}


def _intent_type(intent: str) -> str:
    """Kisan/Admin app ka intent (RATE, SELL...) -> hamara query type."""
    key = (intent or "").upper()
    for token, value in INTENT_MAP.items():
        if token in key:
            return value
    return ""


def ingest_enquiry(data: dict) -> dict:
    """Naya enquiry — Kisan app dashboard form, Admin app ya Sarvam call se.

    Kisan/Admin lambda ka query shape (queryId, mobile, callerName, question,
    summary, intent, needsFollowUp) bhi seedha chalta hai.
    """
    phone = digits(data.get("phone") or data.get("mobile") or data.get("contact")
                   or data.get("user_phone_number") or "")
    if not phone:
        raise ValueError("phone/mobile missing")
    source = data.get("source") or "kisan_app"
    external_id = str(data.get("external_id") or data.get("id") or data.get("enquiry_id")
                      or data.get("queryId") or data.get("query_id") or "")
    if not record_event(source, "enquiry", external_id, data):
        existing = db.q1(
            "SELECT * FROM enquiries WHERE source = ? AND external_id = ?",
            (source, external_id),
        )
        return {"status": "duplicate", "enquiry_id": existing["id"] if existing else None}

    name = (data.get("name") or data.get("callerName") or data.get("farmer_name") or "").strip()
    product = (data.get("product") or data.get("plot") or data.get("project")
               or data.get("crop") or "").strip()
    text = " ".join(
        str(data.get(key) or "")
        for key in ("question", "query", "message", "requirement", "notes", "subject",
                    "summary", "details")
    ).strip()
    if not text:
        text = "general enquiry"

    intent = str(data.get("intent") or "").strip().upper()
    customer = db.upsert_customer(phone, name=name, source=source)
    query_type, confidence = analytics.classify(f"{text} {product}")
    if query_type == "general" and _intent_type(intent):
        query_type = _intent_type(intent)
    answer, answer_source = answer_for(f"{text} {product}", query_type, phone)
    status = "answered" if answer else "open"
    stamp = db.now_iso()
    enquiry_id = db.ex(
        "INSERT INTO enquiries (external_id, source, phone, name, product, query_text, "
        "query_type, status, answer_text, answered_by, answer_source, intent, call_id, "
        "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (external_id, source, phone, name, product, text, query_type, status, answer or "",
         "auto" if answer else "", answer_source, intent or None,
         data.get("callId") or data.get("call_id"), stamp, stamp),
    )

    payload = {
        "enquiry_id": enquiry_id,
        "external_id": external_id,
        "phone": phone,
        "name": name,
        "query": text,
        "query_type": query_type,
        "query_label": analytics.query_label(query_type),
        "answered": bool(answer),
        "answer": answer,
        "answer_source": answer_source,
        "customer_outstanding": (customer or {}).get("outstanding", 0),
    }
    queue_outbox(source, "enquiry_processed", payload)
    if answer:
        queue_outbox("admin_app", "enquiry_answered", payload)
    else:
        outbound.ensure_for_phone(phone)

    return {"status": status, "enquiry_id": enquiry_id, "query_type": query_type,
            "answer": answer, "answer_source": answer_source, "confidence": confidence}


def ingest_ledger(payload) -> dict:
    """Khatabook rows — `{"rows": [...]}` ya unka `{entity, data}` shape dono."""
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict) and payload.get("entity"):
        entity = str(payload.get("entity")).lower()
        data = payload.get("data") or {}
        if entity == "account":
            rows = [{"name": data.get("name"), "phone": data.get("mobile"),
                     "balance": data.get("balance") or data.get("openingBalance")}]
        else:  # entry / payment — account ka balance yahan se nahi milta
            # Phase 2C (BUG-06): pehle entry/payment ka amount "outstanding" ban jaata tha —
            # yaani ₹500 ka payment karne par kisan ka bakaya ₹500 dikhne lagta tha.
            # Ab sirf account row (asli balance) hi outstanding badalta hai.
            rows = [{"name": data.get("accountName") or data.get("name"),
                     "phone": data.get("mobile"),
                     "balance": None,
                     "note": f"{entity}: {data.get('crop') or ''}"}]
    else:
        rows = payload.get("rows", []) if isinstance(payload, dict) else []

    written = 0
    for row in rows:
        phone = digits(row.get("phone") or row.get("mobile") or "")
        name = (row.get("name") or row.get("party") or row.get("party_name") or "").strip()
        if not phone:
            continue
        amount = row.get("balance", row.get("amount", row.get("outstanding")))
        try:
            amount_value = float(str(amount).replace(",", "")) if amount not in (None, "") else None
        except ValueError:
            amount_value = None
        db.upsert_customer(phone, name=name, source="khatabook", outstanding=amount_value)
        db.ex(
            "INSERT INTO ledger (source, party_name, phone, amount, entry_type, note, imported_at) "
            "VALUES ('khatabook', ?, ?, ?, 'sync', ?, ?)",
            (name, phone, amount_value or 0, str(row.get("note") or "")[:200], db.now_iso()),
        )
        written += 1
    return {"rows": len(rows), "written": written}


def ingest_catalog(rows: list[dict]) -> dict:
    """Admin app inventory/pricing rows -> knowledge base entries."""
    written = 0
    for row in rows:
        product = (row.get("product") or row.get("plot") or row.get("title") or "").strip()
        rate = row.get("rate") or row.get("price") or row.get("amount")
        availability = row.get("availability") or row.get("status") or ""
        detail = (row.get("detail") or row.get("description") or "").strip()
        if not product and not detail:
            continue
        bits = []
        if rate not in (None, ""):
            bits.append(f"rate ₹{rate}")
        if availability:
            bits.append(str(availability))
        if detail:
            bits.append(detail)
        answer = " · ".join(bits) or detail
        question = f"{product} ka rate/availability" if product else detail[:80]
        kb.save_entry(
            source="admin_app",
            question=question,
            answer=answer,
            category=kb._guess_category(f"{product} {detail}", "availability"),
            tags=product.lower(),
            meta={"sync": True, "row": row},
        )
        written += 1
    return {"rows": len(rows), "written": written}


# --------------------------------------------------------------------------
# answering an open query (Shubh + admin help)
# --------------------------------------------------------------------------

def set_answer(enquiry_id: int, answer: str, by: str = "shubh",
               create_kb_entry: bool = True) -> dict:
    enquiry = db.q1("SELECT * FROM enquiries WHERE id = ?", (enquiry_id,))
    if not enquiry:
        raise ValueError("Enquiry nahi mili")
    answer = (answer or "").strip()
    if not answer:
        raise ValueError("Answer khaali hai")

    kb_id = None
    if create_kb_entry:
        kb_id = kb.save_entry(
            source="manual",
            question=(enquiry.get("query_text") or "")[:120] or "Open query",
            answer=answer,
            category=enquiry.get("query_type") or "general",
            tags="open-query",
            priority=2,
        )

    db.ex(
        "UPDATE enquiries SET status = 'answered', answer_text = ?, answered_by = ?, "
        "answer_source = 'manual', kb_entry_id = ?, updated_at = ? WHERE id = ?",
        (answer, by, kb_id, db.now_iso(), enquiry_id),
    )

    plan_id = outbound.ensure_for_phone(enquiry["phone"])
    if plan_id:
        item = outbound.get_item(plan_id)
        customer = db.get_customer(enquiry["phone"]) or {}
        db.ex(
            "UPDATE plan_items SET answer_text = ?, script = ?, query_type = ?, updated_at = ? "
            "WHERE id = ?",
            (answer, outbound.build_script(customer, enquiry.get("query_type") or "general", answer),
             enquiry.get("query_type") or "general", db.now_iso(), plan_id),
        )
        db.ex("UPDATE enquiries SET plan_item_id = ? WHERE id = ?", (plan_id, enquiry_id))

    payload = {
        "enquiry_id": enquiry_id,
        "phone": enquiry["phone"],
        "name": enquiry.get("name") or "",
        "query": enquiry.get("query_text") or "",
        "answer": answer,
        "answered_by": by,
        "query_type": enquiry.get("query_type"),
    }
    queue_outbox("kisan_app", "query_answered", payload)
    queue_outbox("admin_app", "query_answered", payload)
    if enquiry.get("source") in TARGETS:
        queue_outbox(enquiry["source"], "query_answered", payload)

    return {"enquiry_id": enquiry_id, "kb_entry_id": kb_id, "plan_item_id": plan_id,
            "answer": answer}


# --------------------------------------------------------------------------
# reporting
# --------------------------------------------------------------------------

CALL_SOURCES = ("sarvam_call", "vobiz", "call", "voice")


def list_enquiries(status: str = "", limit: int = 200, group: str = "") -> list[dict]:
    """group: 'app' = kisaan/admin/khatabook se aayi, 'call' = call se aayi, '' = sab."""
    where, params = [], []
    if status:
        where.append("status = ?")
        params.append(status)
    if group == "call":
        marks = ",".join("?" for _ in CALL_SOURCES)
        where.append(f"COALESCE(source,'') IN ({marks})")
        params.extend(CALL_SOURCES)
    elif group == "app":
        marks = ",".join("?" for _ in CALL_SOURCES)
        where.append(f"COALESCE(source,'') NOT IN ({marks})")
        params.extend(CALL_SOURCES)
    sql = "SELECT * FROM enquiries"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY CASE status WHEN 'open' THEN 0 ELSE 1 END, created_at DESC LIMIT ?"
    return db.q(sql, tuple(params) + (limit,))


def stats() -> dict:
    counts = {r["status"]: r["n"] for r in db.q(
        "SELECT status, COUNT(*) AS n FROM enquiries GROUP BY status")}
    outbox = {r["status"]: r["n"] for r in db.q(
        "SELECT status, COUNT(*) AS n FROM outbox GROUP BY status")}
    return {
        "open": counts.get("open", 0),
        "answered": counts.get("answered", 0),
        "total": sum(counts.values()),
        "outbox_pending": outbox.get("pending", 0),
        "outbox_failed": outbox.get("failed", 0),
    }


# --------------------------------------------------------------------------
# Sarvam voice agent (Shubh ka direct number 08064269488)
# --------------------------------------------------------------------------

def _transcript_text(turns) -> str:
    if not isinstance(turns, list):
        return ""
    lines = []
    for turn in turns:
        if not isinstance(turn, dict):
            continue
        who = "Shubh" if turn.get("role") == "agent" else "Caller"
        text = turn.get("indic_text") or turn.get("en_text") or turn.get("text") or ""
        if text:
            lines.append(f"{who}: {str(text)[:500]}")
    return "\n".join(lines[:200])


def ingest_sarvam_call(data: dict) -> dict:
    """Sarvam voice agent ke webhook se call record + enquiry."""
    import re as _re

    interaction = str(data.get("interaction_id") or "").strip()
    if not interaction:
        raise ValueError("interaction_id missing")
    call_uuid = "sarvam-" + _re.sub(r"[^A-Za-z0-9_.-]", "_", interaction)

    existing = db.call_by_uuid(call_uuid)
    if existing:
        recording = (data.get("recording_url")
                     or (data.get("final_agent_variables") or {}).get("recording_url"))
        if recording and not existing.get("recording_url"):
            db.update_call(existing["id"], recording_url=recording)
        return {"status": "duplicate", "call_id": existing["id"],
                "enquiry_id": None}

    variables = data.get("final_agent_variables") or {}
    transcript = _transcript_text(data.get("interaction_transcript"))
    phone = digits(data.get("user_phone_number") or data.get("phone") or "")
    recording = (data.get("recording_url") or variables.get("recording_url")
                 or (data.get("metadata") or {}).get("recording_url") or "")
    duration = int(float(data.get("duration") or data.get("call_duration") or 0))

    direct = settings.agent_direct_number or settings.main_number
    call = db.get_or_create_call(call_uuid, "inbound", phone, direct,
                                 settings.agent_name, direct)
    stamp = db.now_iso()
    analysed = analytics.analyse_call({**call, "transcript": transcript})
    db.update_call(
        call["id"], transcript=transcript, status="answered", duration=duration,
        answered_at=call.get("answered_at") or stamp, ended_at=stamp,
        recording_url=recording or None, query_type=analysed["query_type"],
        intent_score=analysed["intent_score"],
        summary=analytics.build_summary({**call, "transcript": transcript},
                                        analysed["query_type"]),
    )
    db.refresh_customer(phone, analysed["query_type"], stamp)

    enquiry_id = None
    if variables.get("query_id") or variables.get("query") or variables.get("question"):
        result = ingest_enquiry({
            "source": "sarvam_call",
            "external_id": variables.get("query_id") or interaction,
            "phone": phone,
            "name": variables.get("caller_name") or variables.get("callerName") or "",
            "query": variables.get("query") or variables.get("question") or transcript[:400],
            "intent": variables.get("intent") or "",
            "callId": call_uuid,
        })
        enquiry_id = result.get("enquiry_id")

    # anaaj bechne/kharidne wali baat ho to lead banao aur admin app ko bhejo
    lead = {}
    try:
        from . import leads_bridge
        lead = leads_bridge.handle_call({**call, "customer_name": variables.get("caller_name")
                                         or variables.get("callerName") or ""}, transcript)
    except Exception as exc:
        lead = {"created": False, "reason": repr(exc)[:120]}

    return {"status": "recorded", "call_id": call["id"], "call_uuid": call_uuid,
            "query_type": analysed["query_type"], "enquiry_id": enquiry_id,
            "lead": lead}
