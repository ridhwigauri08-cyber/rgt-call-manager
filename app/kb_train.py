"""KB training loop — call recording, instruction PDF aur text se KB entries.

Flow:
    recording / PDF / text
        -> transcript (Sarvam STT) ya text extract
        -> suggestions (Sarvam LLM ya rule-based fallback)
        -> kb_entries me DRAFT (active = 0)
        -> admin approve -> active = 1 (agent ko turant mil jata hai)

Endpoints:
    POST /api/kb/train/call        call_id se recording -> drafts
    POST /api/kb/train/text        text -> drafts
    POST /api/kb/train/pdf         PDF upload -> drafts
    GET  /api/kb/drafts            pending drafts
    POST /api/kb/drafts/{id}/approve
    POST /api/kb/drafts/{id}/reject
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import httpx
from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse

from . import auth, db, kb
from .uploads import MAX_DOC_BYTES, read_upload
from .config import settings

router = APIRouter()

SARVAM_CHAT = "https://api.sarvam.ai/v1/chat/completions"
SARVAM_STT = "https://api.sarvam.ai/speech-to-text"

SYSTEM_PROMPT = (
    "Tum RGT Gola Gaddi mandi ke knowledge base editor ho. Transcript se sirf woh "
    "sawaal-jawab nikalo jo aage kisi bhi kisan ke kaam aayenge (rate process, timing, "
    "kharcha, deposit, payment, godown, documents). Har entry JSON me do: "
    '{"question": "...", "answer": "...", "category": "price|general|availability|'
    'documents|payment|receipt|account|weather|lead|farmer|query"}. '
    "Agar transcript me koi kaam ki baat nahi hai to khaali array [] lauto. "
    "Sirf JSON array lauto, koi text nahi."
)


# ------------------------------------------------------------------ helpers
def _session(request: Request) -> dict:
    data = auth.read_session(request.cookies.get(auth.COOKIE_NAME))
    if not data:
        raise PermissionError("login chahiye")
    return data


def _err(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"ok": False, "error": message}, status_code=status)


def _transcribe(path: Path) -> tuple[str, str]:
    """Sarvam STT. (text, note) — note khaali ho to sab theek."""
    if not settings.sarvam_api_key:
        return "", "SARVAM_API_KEY set nahi hai — transcript nahi bana"
    try:
        with httpx.Client(timeout=120) as client, path.open("rb") as handle:
            resp = client.post(
                SARVAM_STT,
                headers={"api-subscription-key": settings.sarvam_api_key},
                files={"file": (path.name, handle, "audio/mpeg")},
                data={"model": "saarika:v2", "language_code": "hi-IN"},
            )
        if resp.status_code >= 400:
            return "", f"Sarvam STT {resp.status_code}: {resp.text[:150]}"
        return (resp.json() or {}).get("transcript", ""), ""
    except Exception as exc:
        return "", f"STT fail: {str(exc)[:150]}"


def _llm_suggestions(text: str) -> tuple[list[dict], str]:
    """Sarvam chat se Q/A pairs. Key na ho ya fail ho to ([], note)."""
    if not settings.sarvam_api_key:
        return [], "SARVAM_API_KEY nahi hai — rule-based extraction use hui"
    try:
        with httpx.Client(timeout=90) as client:
            resp = client.post(
                SARVAM_CHAT,
                headers={"api-subscription-key": settings.sarvam_api_key},
                json={
                    "model": "sarvam-105b",
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": text[:12000]},
                    ],
                    "max_tokens": 1500,
                    "temperature": 0.2,
                },
            )
        if resp.status_code >= 400:
            return [], f"Sarvam chat {resp.status_code}: {resp.text[:150]}"
        content = ""
        data = resp.json() or {}
        for choice in data.get("choices") or []:
            content += ((choice.get("message") or {}).get("content") or "")
        match = re.search(r"\[.*\]", content, re.S)
        if not match:
            return [], "LLM ne JSON array nahi diya"
        rows = json.loads(match.group(0))
        clean = []
        for row in rows if isinstance(rows, list) else []:
            q = str(row.get("question") or "").strip()
            a = str(row.get("answer") or "").strip()
            if len(q) > 5 and len(a) > 5:
                clean.append({"question": q[:300], "answer": a[:1500],
                              "category": str(row.get("category") or "general")[:40]})
        return clean[:15], ""
    except Exception as exc:
        return [], f"LLM fail: {str(exc)[:150]}"


def _rule_suggestions(text: str) -> list[dict]:
    """LLM ke bina: transcript ki lines se sawaal-jawab jodi banata hai."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    pairs: list[dict] = []
    question = ""
    for line in lines:
        lower = line.lower()
        is_user = lower.startswith(("user:", "kisan:", "caller:", "customer:"))
        is_agent = lower.startswith(("agent:", "shubh:", "bot:", "assistant:"))
        body = re.sub(r"^[A-Za-z\u0900-\u097F ]{2,12}:", "", line).strip()
        if is_user and "?" in body or is_user and len(body) > 10:
            question = body
        elif is_agent and question and len(body) > 15:
            pairs.append({"question": question[:300], "answer": body[:1500],
                          "category": kb._guess_category(question)})
            question = ""
    return pairs[:15]


def _suggest(text: str) -> tuple[list[dict], str]:
    rows, note = _llm_suggestions(text)
    if rows:
        return rows, note
    return _rule_suggestions(text), note or "rule-based extraction"


def _save_drafts(rows: list[dict], origin: str, meta: dict) -> list[int]:
    stamp = db.now_iso()
    ids: list[int] = []
    for row in rows:
        entry_id = db.ex(
            "INSERT INTO kb_entries (source, category, question, answer, tags, priority, "
            "active, created_at, updated_at, meta) VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?, ?)",
            ("trained", row.get("category") or "general", row["question"], row["answer"],
             origin, stamp, stamp, json.dumps(meta, ensure_ascii=False)),
        )
        ids.append(entry_id)
    return ids


def _call_recording(call_id: int) -> tuple[str, str]:
    row = db.q("SELECT recording_url, transcript FROM calls WHERE id = ?", (call_id,))
    if not row:
        return "", "call nahi mila"
    call = row[0]
    if call.get("transcript"):
        return call["transcript"], ""
    url = (call.get("recording_url") or "").strip()
    if not url:
        return "", "is call par recording ya transcript nahi hai"
    try:
        with httpx.Client(timeout=120) as client:
            audio = client.get(url)
        if audio.status_code >= 400:
            return "", f"recording download {audio.status_code}"
        uploads = settings.data_dir / "uploads"
        uploads.mkdir(parents=True, exist_ok=True)
        stored = uploads / f"call-{call_id}.mp3"
        stored.write_bytes(audio.content)
    except Exception as exc:
        return "", f"recording download fail: {str(exc)[:120]}"
    return _transcribe(stored)


def _pdf_text(data: bytes) -> tuple[str, str]:
    try:
        import io

        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        return text.strip(), ""
    except Exception as exc:
        return "", f"PDF padha nahi ja saka: {str(exc)[:120]}"


# ------------------------------------------------------------------- routes
@router.post("/api/kb/train/call")
async def train_call(request: Request):
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)
    body = await request.json()
    call_id = body.get("call_id")
    if not call_id:
        return _err("call_id chahiye")

    text, note = _call_recording(int(call_id))
    if not text:
        return _err(note or "transcript nahi mila", 422)

    rows, llm_note = _suggest(text)
    ids = _save_drafts(rows, "call", {"call_id": call_id})
    return {"ok": True, "call_id": call_id, "transcript_chars": len(text),
            "drafts": len(ids), "ids": ids, "note": note or llm_note}


@router.post("/api/kb/train/text")
async def train_text(request: Request):
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)
    body = await request.json()
    text = (body.get("text") or "").strip()
    if len(text) < 20:
        return _err("text bahut chhota hai")
    rows, note = _suggest(text)
    ids = _save_drafts(rows, "text", {"title": (body.get("title") or "")[:120]})
    return {"ok": True, "drafts": len(ids), "ids": ids, "note": note}


@router.post("/api/kb/train/pdf")
async def train_pdf(request: Request, file: UploadFile = File(...), title: str = Form("")):
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)
    data = await read_upload(file, limit=MAX_DOC_BYTES, label="training file")
    text, note = _pdf_text(data)
    if not text:
        return _err(note or "PDF me text nahi mila", 422)
    rows, llm_note = _suggest(text)
    ids = _save_drafts(rows, "pdf", {"title": title or (file.filename or "")[:120]})
    return {"ok": True, "filename": file.filename, "chars": len(text),
            "drafts": len(ids), "ids": ids, "note": note or llm_note}


@router.get("/api/kb/drafts")
def list_drafts(request: Request, limit: int = 100):
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)
    rows = db.q(
        "SELECT id, category, question, answer, tags, meta, created_at FROM kb_entries "
        "WHERE active = 0 AND source = 'trained' ORDER BY id DESC LIMIT ?",
        (min(limit, 300),),
    )
    return {"ok": True, "items": rows, "count": len(rows)}


@router.post("/api/kb/drafts/{entry_id}/approve")
def approve_draft(request: Request, entry_id: int):
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)
    kb.update_entry(entry_id, active=1, priority=5)
    return {"ok": True, "id": entry_id, "active": True}


@router.post("/api/kb/drafts/{entry_id}/reject")
def reject_draft(request: Request, entry_id: int):
    try:
        _session(request)
    except PermissionError:
        return _err("login chahiye", 401)
    kb.delete_entry(entry_id)
    return {"ok": True, "id": entry_id, "deleted": True}
