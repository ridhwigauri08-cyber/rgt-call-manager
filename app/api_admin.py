"""Mobile app ke liye JSON APIs — users, KB, audio, enquiry detail, plan, reset.

Yeh router main app me include hota hai (app/main.py), taaki phone app
dashboard wala hi session cookie use kar sake.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import httpx
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from . import analytics, auth, db, kb, outbound, sync
from .uploads import read_upload
from .config import fmt_phone, settings

router = APIRouter()

RESET_TABLES = [
    "call_events", "calls", "enquiries", "plan_items", "customers",
    "ledger", "outbox", "sync_events", "kb_imports",
]

INSTRUCTIONS = [
    "Call aane par 3 second ke andar uthayein; 'RGT Call Manager, main Shubh bol raha hoon' se shuru karein.",
    "Caller ka naam aur number confirm karein, phir ek sawaal me zarurat samajhein.",
    "Rate, availability, registry, payment — jawab hamesha Knowledge Base se dein, apne se number na banayein.",
    "Jawab na mile to Enquiries tab me 'open query' bana kar likh dein; team 24 ghante me call karegi.",
    "Har call ke baad outcome (Interested / Site visit fixed / Booking done) zaroor set karein.",
    "Outbound call se pehle script padh lein — script me wahi jawab hai jo KB me hai.",
    "Caller ki baat sunne ke baad hi bolna shuru karein; beech me na kaatein.",
    "Recording wali call me caller ko bata dein ki call quality ke liye record ho rahi hai.",
]

ABOUT = {
    "app": "RGT Call Manager",
    "subtitle": "An Initiative of RGT Group, Telhara, Nalanda, Bihar",
    "handles": "RGT Gola Gaddi aur RGT The Smart Choice ke brand operations ki enquiry, "
               "aur RGT Group ke baaki sabhi brands ki service.",
    "enquiry_number": fmt_phone(settings.main_number),
    "voice_agent": fmt_phone(settings.agent_direct_number) if settings.agent_direct_number else "",
}


# --------------------------------------------------------------------------
# session helpers
# --------------------------------------------------------------------------

def _session(request: Request) -> dict:
    data = auth.read_session(request.cookies.get(auth.COOKIE_NAME))
    if not data:
        raise HTTPException(status_code=307, headers={"Location": "/login"})
    return data


def _role(username: str) -> str:
    row = db.q1("SELECT role FROM users WHERE username = ?", (username,))
    if row and row.get("role"):
        return row["role"]
    return "admin" if username == settings.admin_user else "executive"


def _admin(request: Request) -> dict:
    user = _session(request)
    if _role(user.get("u", "")) != "admin":
        raise HTTPException(status_code=403, detail="Sirf admin ye kaam kar sakta hai")
    return user


# --------------------------------------------------------------------------
# me + users
# --------------------------------------------------------------------------

@router.get("/api/me")
async def api_me(request: Request):
    user = _session(request)
    return JSONResponse({"username": user.get("u"), "role": _role(user.get("u", ""))})


@router.get("/api/users")
async def api_users(request: Request):
    _session(request)
    rows = db.q("SELECT id, username, role, created_at FROM users ORDER BY id")
    users = [{"id": r["id"], "username": r["username"], "role": r["role"] or "executive",
              "created_at": r["created_at"]} for r in rows]
    users.insert(0, {"id": 0, "username": settings.admin_user, "role": "admin",
                     "created_at": None, "builtin": True})
    return JSONResponse({"users": users})


@router.post("/api/users")
async def api_user_create(request: Request, username: str = Form(""),
                          password: str = Form(""), role: str = Form("executive")):
    _admin(request)
    username = username.strip().lower()
    if len(username) < 3 or len(password) < 6:
        raise HTTPException(status_code=400, detail="Username 3+ aur password 6+ character ka ho")
    if role not in {"admin", "executive"}:
        raise HTTPException(status_code=400, detail="Role admin ya executive ho sakta hai")
    if db.q1("SELECT id FROM users WHERE username = ?", (username,)):
        raise HTTPException(status_code=400, detail="Yeh username pehle se hai")
    user_id = db.ex(
        "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
        (username, auth.hash_password(password), role, db.now_iso()),
    )
    return JSONResponse({"ok": True, "id": user_id, "username": username, "role": role})


@router.patch("/api/users/{user_id}")
async def api_user_update(request: Request, user_id: int, username: str = Form(""),
                          password: str = Form(""), role: str = Form("")):
    _admin(request)
    row = db.q1("SELECT * FROM users WHERE id = ?", (user_id,))
    if not row:
        raise HTTPException(status_code=404, detail="User nahi mila")
    fields = {"updated": True}
    sets, params = [], []
    if username.strip() and username.strip().lower() != row["username"]:
        if db.q1("SELECT id FROM users WHERE username = ?", (username.strip().lower(),)):
            raise HTTPException(status_code=400, detail="Yeh username pehle se hai")
        sets.append("username = ?")
        params.append(username.strip().lower())
    if password:
        if len(password) < 6:
            raise HTTPException(status_code=400, detail="Password 6+ character ka ho")
        sets.append("password_hash = ?")
        params.append(auth.hash_password(password))
    if role in {"admin", "executive"}:
        sets.append("role = ?")
        params.append(role)
    if not sets:
        return JSONResponse({"ok": True, "changed": False})
    db.ex(f"UPDATE users SET {', '.join(sets)} WHERE id = ?", tuple(params) + (user_id,))
    return JSONResponse({"ok": True, "changed": True})


@router.delete("/api/users/{user_id}")
async def api_user_delete(request: Request, user_id: int):
    _admin(request)
    row = db.q1("SELECT username FROM users WHERE id = ?", (user_id,))
    if not row:
        raise HTTPException(status_code=404, detail="User nahi mila")
    if row["username"] == settings.admin_user:
        raise HTTPException(status_code=400, detail="Built-in admin delete nahi hota")
    db.ex("DELETE FROM users WHERE id = ?", (user_id,))
    return JSONResponse({"ok": True, "deleted": row["username"]})


# --------------------------------------------------------------------------
# knowledge base
# --------------------------------------------------------------------------

@router.get("/api/kb")
async def api_kb_list(request: Request, q: str = "", category: str = "", source: str = ""):
    _session(request)
    rows = kb.list_entries(category=category, source=source, search=q)
    return JSONResponse({"count": len(rows), "entries": [
        {
            "id": r["id"],
            "question": r.get("question") or "",
            "answer": r.get("answer") or "",
            "category": r.get("category") or "general",
            "tags": r.get("tags") or "",
            "source": r.get("source") or "manual",
        }
        for r in rows
    ]})


@router.post("/api/kb")
async def api_kb_add(request: Request, question: str = Form(""), answer: str = Form(""),
                     category: str = Form("general"), tags: str = Form("")):
    _session(request)
    if not answer.strip():
        raise HTTPException(status_code=400, detail="Answer khaali nahi ho sakta")
    entry_id = kb.save_entry("manual", question.strip(), answer.strip(), category, tags)
    return JSONResponse({"ok": True, "id": entry_id})


@router.patch("/api/kb/{entry_id}")
async def api_kb_update(request: Request, entry_id: int, question: str = Form(""),
                        answer: str = Form(""), category: str = Form(""),
                        tags: str = Form("")):
    _session(request)
    if not db.q1("SELECT id FROM kb_entries WHERE id = ?", (entry_id,)):
        raise HTTPException(status_code=404, detail="Entry nahi mili")
    kb.update_entry(entry_id, question=question, answer=answer,
                    category=category or "general", tags=tags)
    return JSONResponse({"ok": True, "id": entry_id})


@router.delete("/api/kb/{entry_id}")
async def api_kb_delete(request: Request, entry_id: int):
    _session(request)
    kb.delete_entry(entry_id)
    return JSONResponse({"ok": True, "deleted": entry_id})


@router.post("/api/kb/upload")
async def api_kb_upload(request: Request, source: str = Form("admin_app"),
                        file: UploadFile = File(...)):
    _session(request)
    if source not in kb.SOURCES:
        raise HTTPException(status_code=400, detail="Galat source")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".csv", ".xlsx", ".xlsm", ".txt"}:
        raise HTTPException(status_code=400, detail="Sirf .csv ya .xlsx chalega")
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
        handle.write(await read_upload(file, label="upload"))
        temp_path = Path(handle.name)
    try:
        report = kb.import_file(temp_path, source, file.filename)
    finally:
        temp_path.unlink(missing_ok=True)
    return JSONResponse({"ok": True, "report": report})


# --------------------------------------------------------------------------
# enquiry detail
# --------------------------------------------------------------------------

@router.get("/api/enquiries/{enquiry_id}")
async def api_enquiry_detail(request: Request, enquiry_id: int):
    _session(request)
    row = db.q1("SELECT * FROM enquiries WHERE id = ?", (enquiry_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Enquiry nahi mili")
    calls = db.q(
        "SELECT id, status, query_type, started_at, duration, recording_url "
        "FROM calls WHERE from_number = ? ORDER BY started_at DESC LIMIT 5",
        (row["phone"],),
    )
    customer = db.get_customer(row["phone"]) or {}
    return JSONResponse({
        "enquiry": {
            "id": row["id"],
            "source": row["source"],
            "phone": fmt_phone(row["phone"]),
            "name": row.get("name") or "",
            "query": row.get("query_text") or "",
            "query_type": row["query_type"],
            "query_label": analytics.query_label(row["query_type"]),
            "status": row["status"],
            "answer": row.get("answer_text") or "",
            "answer_source": row.get("answer_source") or "",
            "answered_by": row.get("answered_by") or "",
            "created_ist": db.to_ist(row["created_at"]),
        },
        "customer": {
            "name": customer.get("name") or "",
            "call_count": customer.get("call_count") or 0,
            "outstanding": float(customer.get("outstanding") or 0),
            "last_query_type": customer.get("last_query_type") or "",
        },
        "calls": calls,
    })


# --------------------------------------------------------------------------
# plan + audio
# --------------------------------------------------------------------------

@router.post("/api/plan/generate")
async def api_plan_generate(request: Request):
    _session(request)
    result = outbound.generate()
    return JSONResponse({"ok": True, **result, "stats": outbound.stats()})


def _transcribe(path: Path) -> tuple[str, str]:
    """Sarvam STT se transcript. (text, note) lautata hai."""
    if not settings.sarvam_api_key:
        return "", "SARVAM_API_KEY set nahi hai — transcript nahi bana"
    try:
        with httpx.Client(timeout=90) as client, path.open("rb") as handle:
            resp = client.post(
                "https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": settings.sarvam_api_key},
                files={"file": (path.name, handle, "audio/mpeg")},
                data={"model": "saarika:v2", "language_code": "hi-IN"},
            )
        if resp.status_code >= 400:
            return "", f"Sarvam STT {resp.status_code}: {resp.text[:150]}"
        return (resp.json() or {}).get("transcript", ""), ""
    except Exception as exc:  # network/parse
        return "", f"STT fail: {str(exc)[:150]}"


@router.post("/api/audio")
async def api_audio(request: Request, phone: str = Form(""),
                    file: UploadFile = File(...)):
    """Caller ki call ka audio — transcript nikal kar enquiry + KB suggestion banata hai."""
    _session(request)
    suffix = Path(file.filename or "audio.mp3").suffix.lower() or ".mp3"
    uploads = settings.data_dir / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    stamp = db.now_iso().replace(":", "-")
    stored = uploads / f"{stamp}{suffix}"
    stored.write_bytes(await read_upload(file, label="upload"))

    transcript, note = _transcribe(stored)
    result = {"ok": True, "stored": stored.name, "transcript": transcript,
              "note": note, "enquiry_id": None, "suggestion": ""}
    if transcript:
        query_type, _ = analytics.classify(transcript)
        answer, source = sync.answer_for(transcript, query_type, phone)
        enquiry_id = sync.ingest_enquiry({
            "source": "audio_upload",
            "external_id": stored.name,
            "phone": phone or "0000000000",
            "query": transcript[:600],
        }).get("enquiry_id")
        result.update({
            "query_type": query_type,
            "query_label": analytics.query_label(query_type),
            "matched_answer": answer,
            "answer_source": source,
            "enquiry_id": enquiry_id,
            "suggestion": "" if answer else f"Is topic ka jawab KB me add karein: {analytics.query_label(query_type)}",
        })
    return JSONResponse(result)


# --------------------------------------------------------------------------
# admin reset + info
# --------------------------------------------------------------------------

@router.post("/api/admin/reset")
async def api_admin_reset(request: Request, confirm: str = Form("")):
    """Demo/transactional data server se delete — sirf admin."""
    _admin(request)
    if confirm.strip().upper() != "RESET":
        raise HTTPException(status_code=400, detail="Confirm me RESET likhein")
    counts = {}
    for table in RESET_TABLES:
        row = db.q1(f"SELECT COUNT(*) AS n FROM {table}") or {"n": 0}
        db.ex(f"DELETE FROM {table}")
        counts[table] = row["n"]
    db.set_setting("live_mode", "1")
    return JSONResponse({"ok": True, "deleted": counts,
                         "kept": ["kb_entries", "users", "settings", "connectors"]})


@router.get("/api/info")
async def api_info():
    return JSONResponse({"instructions": INSTRUCTIONS, "about": ABOUT})
