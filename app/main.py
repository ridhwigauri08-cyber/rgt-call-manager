"""RGT Gola Gaddi Call Manager — FastAPI application.

Two halves:
  * /vobiz/*  — webhooks Vobiz calls, no login (shared token instead)
  * everything else — the dashboard, behind a login cookie
"""
from __future__ import annotations

import csv
import hmac
import io
import json
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import (HTMLResponse, JSONResponse, PlainTextResponse,
                               RedirectResponse, Response)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import analytics, api_admin, api_live, api_mcp, auth, db, kb, kb_train, outbound, sync, vobiz
from .uploads import MAX_DOC_BYTES, read_upload
from .config import BASE_DIR, digits, fmt_phone, settings

BUILD = "2026-12-20 · v2.1.0"
APP_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="RGT Gola Gaddi Call Manager", lifespan=lifespan,
              docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
app.include_router(api_admin.router)
app.include_router(api_mcp.router)
app.include_router(api_live.router)
app.include_router(kb_train.router)
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
templates.env.globals.update(
    fmt_phone=fmt_phone,
    to_ist=db.to_ist,
    fmt_duration=db.fmt_duration,
    query_label=analytics.query_label,
    QUERY_TYPES=analytics.QUERY_TYPES,
    DISPOSITIONS=analytics.DISPOSITIONS,
    PLAN_STATUSES=outbound.PLAN_STATUSES,
    BUILD=BUILD,
    settings=settings,
    org=settings.org_name,
    main_number=fmt_phone(settings.main_number),
)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def render(request: Request, name: str, **context) -> HTMLResponse:
    user = auth.read_session(request.cookies.get(auth.COOKIE_NAME))
    context.setdefault("user", user)
    context.setdefault("nav", "")
    return templates.TemplateResponse(request=request, name=name, context=context)


def require(request: Request) -> dict:
    user = auth.read_session(request.cookies.get(auth.COOKIE_NAME))
    if not user:
        raise HTTPException(status_code=307, headers={"Location": "/login"})
    return user


def pick(data: dict, *keys, default: str = "") -> str:
    lowered = {str(k).lower(): v for k, v in data.items()}
    for key in keys:
        value = lowered.get(key.lower())
        if value not in (None, ""):
            return str(value)
    return default


async def params(request: Request) -> dict:
    data: dict = dict(request.query_params)
    if request.method == "POST":
        ctype = (request.headers.get("content-type") or "").lower()
        if "application/json" in ctype:
            try:
                body = await request.json()
                if isinstance(body, dict):
                    data.update(body)
            except ValueError:
                pass
        else:
            try:
                form = await request.form()
                data.update({k: v for k, v in form.items() if isinstance(v, str)})
            except Exception:
                pass
    return data


def check_webhook(request: Request) -> None:
    """Vobiz webhook token — fail closed.

    Phase 0: pehle WEBHOOK_TOKEN khaali hone par ye check hi nahi karta tha,
    isliye koi bhi /vobiz/recording ya /vobiz/transcription par forged data
    bhej kar kisi bhi call ka transcript/recording badal sakta tha.
    """
    if not settings.webhook_token:
        raise HTTPException(
            status_code=503,
            detail="webhook token set nahi hai (WEBHOOK_TOKEN)",
        )
    token = request.query_params.get("token") or ""
    if not hmac.compare_digest(token, settings.webhook_token):
        raise HTTPException(status_code=403, detail="invalid webhook token")


def xml(body: str) -> Response:
    return Response(content=vobiz.xml_response(body), media_type="application/xml")


def int_or_zero(value) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def finish_call(call: dict, status: str, duration: int = 0, hangup_cause: str = "") -> None:
    """Persist the end state, classify the call and refresh the customer."""
    patch = {
        "status": status,
        "duration": duration or call.get("duration") or 0,
        "ended_at": db.now_iso(),
        "hangup_cause": hangup_cause or call.get("hangup_cause"),
    }
    merged = {**call, **patch}
    result = analytics.analyse_call(merged)
    patch.update(result)
    db.update_call(call["id"], **patch)
    if call.get("direction") == "inbound":
        db.refresh_customer(call.get("from_number") or "", result["query_type"],
                            call.get("started_at") or db.now_iso())
        if status in {"missed", "no_answer", "failed"}:
            outbound.ensure_for_phone(call.get("from_number") or "")


# --------------------------------------------------------------------------
# Vobiz webhooks
# --------------------------------------------------------------------------

@app.api_route("/vobiz/answer", methods=["GET", "POST"])
async def vobiz_answer(request: Request):
    """Inbound call on 8310433838: greet, start recording, bridge to Shubh."""
    check_webhook(request)
    data = await params(request)
    call_uuid = pick(data, "CallUUID", "call_uuid", "RequestUUID", default=f"in-{db.now_iso()}")
    caller = digits(pick(data, "From", "from", "Caller"))
    called = digits(pick(data, "To", "to", "Called", default=settings.main_number))
    agents = db.agent_numbers()
    call = db.get_or_create_call(call_uuid, "inbound", caller, called,
                                 settings.agent_name, agents[0] if agents else "")
    db.add_event(call_uuid, "answer", data)
    db.update_call(call["id"], status="ringing",
                   started_at=call.get("started_at") or db.now_iso())

    numbers = [n for n in agents if n]
    backup = db.backup_number()
    if backup and backup not in numbers:
        numbers.append(backup)

    body = vobiz.speak(db.greeting_text())
    if settings.record_calls:
        body += vobiz.record_session(
            vobiz.webhook_url("/vobiz/recording", call_uuid=call_uuid),
            max_length=settings.max_call_seconds,
        )
    if numbers:
        body += vobiz.dial(
            numbers,
            caller_id=settings.main_number,
            action_url=vobiz.webhook_url("/vobiz/dial-action", call_uuid=call_uuid),
            callback_url=vobiz.webhook_url("/vobiz/dial-status", call_uuid=call_uuid),
            timeout=settings.dial_timeout,
            time_limit=settings.max_call_seconds,
        )
        body += vobiz.speak(
            f"Abhi hamari team available nahi hai. Hum aapko {fmt_phone(caller)} par "
            "wapas call karenge. Dhanyavaad."
        )
    else:
        body += vobiz.speak("Hamari team abhi available nahi hai. Kripya thodi der baad call karein.")
    body += vobiz.hangup()
    return xml(body)


@app.api_route("/vobiz/dial-status", methods=["GET", "POST"])
async def vobiz_dial_status(request: Request):
    """Real-time B-leg events (DialAnswer / DialConnected / DialHangup)."""
    check_webhook(request)
    data = await params(request)
    call_uuid = pick(data, "CallUUID", "call_uuid")
    db.add_event(call_uuid, f"dial:{pick(data, 'Event', 'event', default='status')}", data)
    call = db.call_by_uuid(call_uuid)
    if call:
        patch: dict = {}
        bleg = pick(data, "DialBLegUUID", "dial_bleg_uuid")
        if bleg and not call.get("recording_id"):
            pass
        event = pick(data, "Event", "event").lower()
        if event in {"dialanswer", "dialconnected"}:
            patch.update(status="answered",
                         answered_at=call.get("answered_at") or db.now_iso())
        db.update_call(call["id"], **patch) if patch else None
    return Response(status_code=204)


@app.api_route("/vobiz/dial-action", methods=["GET", "POST"])
async def vobiz_dial_action(request: Request):
    """Returned after <Dial> finishes — decides answered vs missed."""
    check_webhook(request)
    data = await params(request)
    call_uuid = pick(data, "CallUUID", "call_uuid")
    call = db.call_by_uuid(call_uuid) or db.get_or_create_call(
        call_uuid or f"unknown-{db.now_iso()}", "inbound")
    db.add_event(call_uuid, "dial-action", data)
    bleg = pick(data, "DialBLegUUID", "dial_bleg_uuid")
    duration = int_or_zero(pick(data, "DialRingDuration", "Duration", "dial_duration"))
    cause = pick(data, "DialHangupCause", "HangupCause", "dial_status", default="")

    if bleg:
        db.update_call(call["id"], status="answered",
                       answered_at=call.get("answered_at") or db.now_iso(),
                       duration=duration or call.get("duration") or 0)
        return xml(vobiz.hangup())

    db.update_call(call["id"], status="missed", hangup_cause=cause or "NO_ANSWER",
                   duration=0)
    finish_call(db.get_call(call["id"]) or call, "missed", 0, cause or "NO_ANSWER")
    return xml(vobiz.speak("Hamari team call nahi utha payi. Hum aapko wapas call karenge.") + vobiz.hangup())


@app.api_route("/vobiz/hangup", methods=["GET", "POST"])
async def vobiz_hangup(request: Request):
    """End of the A-leg: duration, cause, final status."""
    check_webhook(request)
    data = await params(request)
    call_uuid = pick(data, "CallUUID", "call_uuid")
    call = db.call_by_uuid(call_uuid)
    if not call:
        return Response(status_code=204)
    db.add_event(call_uuid, "hangup", data)
    duration = int_or_zero(pick(data, "Duration", "BillDuration", "CallDuration"))
    cause = pick(data, "HangupCause", "hangup_cause", default="")
    answered = bool(call.get("answered_at")) or call.get("status") == "answered"
    status = "answered" if answered else "missed"
    if cause.upper() in {"CALL_REJECTED", "USER_BUSY"} and not answered:
        status = "no_answer"
    finish_call(call, status, duration, cause)
    return Response(status_code=204)


@app.api_route("/vobiz/recording", methods=["GET", "POST"])
async def vobiz_recording(request: Request):
    """RecordStop: save the recording URL against the call."""
    check_webhook(request)
    data = await params(request)
    call_uuid = pick(data, "call_uuid", "CallUUID")
    call = db.call_by_uuid(call_uuid)
    if not call:
        return Response(status_code=204)
    url = pick(data, "record_url", "RecordUrl", "RecordingUrl", "recording_url")
    db.add_event(call_uuid, "recording", data)
    db.update_call(
        call["id"],
        recording_url=url,
        recording_id=pick(data, "recording_id", "RecordingID"),
        duration=int_or_zero(pick(data, "recording_duration", "RecordingDuration"))
        or call.get("duration") or 0,
    )
    return Response(status_code=204)


@app.api_route("/vobiz/transcription", methods=["GET", "POST"])
async def vobiz_transcription(request: Request):
    """Auto-transcription callback: store text and re-classify the call."""
    check_webhook(request)
    data = await params(request)
    call_uuid = pick(data, "call_uuid", "CallUUID")
    call = db.call_by_uuid(call_uuid)
    if not call:
        return Response(status_code=204)
    text = pick(data, "transcription", "Transcription", "text", "transcript")
    if not text:
        return Response(status_code=204)
    result = analytics.analyse_call({**call, "transcript": text})
    db.update_call(call["id"], transcript=text[:20000], query_type=result["query_type"],
                   intent_score=result["intent_score"],
                   summary=analytics.build_summary({**call, "transcript": text},
                                                   result["query_type"]))
    db.refresh_customer(call.get("from_number") or "", result["query_type"])
    return Response(status_code=204)


@app.api_route("/vobiz/outbound-answer", methods=["GET", "POST"])
async def vobiz_outbound_answer(request: Request):
    """Outbound plan call: agent picked up, now bridge the customer."""
    check_webhook(request)
    data = await params(request)
    plan_id = int_or_zero(request.query_params.get("plan_id"))
    item = outbound.get_item(plan_id) if plan_id else None
    call_uuid = pick(data, "CallUUID", "call_uuid")
    mode = db.get_setting("outbound_mode", "agent_first") or "agent_first"

    if not item:
        return xml(vobiz.speak("Plan item nahi mila.") + vobiz.hangup())

    customer = digits(item["phone"])
    body = vobiz.speak(
        f"RGT Gola Gaddi outbound call. Aapka customer {fmt_phone(customer)} se "
        "connect kar rahe hain. Kripya line par rahein."
    )
    if settings.record_calls:
        body += vobiz.record_session(
            vobiz.webhook_url("/vobiz/recording", call_uuid=call_uuid),
            max_length=settings.max_call_seconds,
        )
    body += vobiz.dial(
        [customer],
        caller_id=settings.outbound_caller_id,
        action_url=vobiz.webhook_url("/vobiz/outbound-action", plan_id=plan_id,
                                     call_uuid=call_uuid),
        callback_url=vobiz.webhook_url("/vobiz/dial-status", call_uuid=call_uuid),
        timeout=settings.dial_timeout,
        time_limit=settings.max_call_seconds,
    )
    body += vobiz.speak("Customer ne call nahi uthaya. Dhanyavaad.") + vobiz.hangup()
    return xml(body)


@app.api_route("/vobiz/outbound-action", methods=["GET", "POST"])
async def vobiz_outbound_action(request: Request):
    check_webhook(request)
    data = await params(request)
    plan_id = int_or_zero(request.query_params.get("plan_id"))
    call_uuid = pick(data, "CallUUID", "call_uuid")
    bleg = pick(data, "DialBLegUUID", "dial_bleg_uuid")
    call = db.call_by_uuid(call_uuid)
    if call:
        db.add_event(call_uuid, "outbound-action", data)
        if bleg:
            db.update_call(call["id"], status="answered",
                           answered_at=call.get("answered_at") or db.now_iso())
        else:
            finish_call(call, "no_answer", 0, pick(data, "DialHangupCause", default="NO_ANSWER"))
    if plan_id:
        outbound.update_status(plan_id, "called" if bleg else "unreachable")
    return xml(vobiz.hangup())


@app.api_route("/vobiz/transfer", methods=["GET", "POST"])
async def vobiz_transfer(request: Request):
    """Transfer target: bridge a live call to Shubh."""
    check_webhook(request)
    data = await params(request)
    call_uuid = pick(data, "CallUUID", "call_uuid")
    db.add_event(call_uuid, "transfer", data)
    numbers = [n for n in db.agent_numbers() if n] or [settings.backup_number]
    body = vobiz.speak("Aapka call hamari team ko transfer kar rahe hain. Kripya hold karein.")
    body += vobiz.dial(
        [n for n in numbers if n],
        caller_id=settings.main_number,
        action_url=vobiz.webhook_url("/vobiz/dial-action", call_uuid=call_uuid),
        callback_url=vobiz.webhook_url("/vobiz/dial-status", call_uuid=call_uuid),
        timeout=settings.dial_timeout,
        time_limit=settings.max_call_seconds,
    )
    body += vobiz.speak("Team available nahi hai. Hum wapas call karenge.") + vobiz.hangup()
    return xml(body)


# --------------------------------------------------------------------------
# auth
# --------------------------------------------------------------------------

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if auth.read_session(request.cookies.get(auth.COOKIE_NAME)):
        return RedirectResponse("/", status_code=303)
    return render(request, "login.html", error="")


@app.post("/login")
async def login_submit(request: Request, username: str = Form(""), password: str = Form("")):
    errors = list(getattr(settings, "config_errors", []))
    if any("ADMIN_PASSWORD" in e for e in errors):
        return JSONResponse(
            {"ok": False, "error": "Server config adhura: " + "; ".join(errors)},
            status_code=503,
        )
    if not auth.check_credentials(username.strip(), password):
        return render(request, "login.html", error="Galat username ya password.")
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(
        auth.COOKIE_NAME, auth.make_session(username.strip()),
        max_age=settings.session_hours * 3600, httponly=True,
        samesite="lax", secure=settings.cookie_secure,
    )
    return response


@app.post("/logout")
async def logout():
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(auth.COOKIE_NAME)
    return response


# --------------------------------------------------------------------------
# dashboard
# --------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, days: int = 30):
    require(request)
    stats = db.call_stats(days)
    plan = outbound.stats()
    return render(
        request, "dashboard.html", nav="dashboard", days=days,
        stats=stats, plan=plan,
        breakdown=db.query_breakdown(days),
        hours=db.hourly_breakdown(days),
        insights=analytics.insights(days),
        recent=db.list_calls(days=days, limit=12),
        kb_stats=kb.stats(),
        sync_stats=sync.stats(),
        pending=outbound.list_items(status="pending", limit=6),
    )


@app.get("/calls", response_class=HTMLResponse)
async def calls_page(request: Request, direction: str = "", status: str = "",
                     query_type: str = "", q: str = "", days: int = 30):
    require(request)
    rows = db.list_calls(direction=direction, status=status, query_type=query_type,
                         search=q, days=days, limit=300)
    return render(request, "calls.html", nav="calls", calls=rows, direction=direction,
                  status=status, query_type=query_type, q=q, days=days)


@app.get("/calls/{call_id}", response_class=HTMLResponse)
async def call_detail(request: Request, call_id: int, saved: str = "", error: str = ""):
    require(request)
    call = db.get_call(call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call nahi mila")
    events = db.q(
        "SELECT * FROM call_events WHERE call_uuid = ? ORDER BY id DESC LIMIT 40",
        (call.get("call_uuid"),),
    )
    customer = db.get_customer(call.get("from_number") or "")
    related = db.q(
        "SELECT * FROM calls WHERE from_number = ? AND id != ? ORDER BY started_at DESC LIMIT 8",
        (call.get("from_number"), call_id),
    )
    return render(request, "call_detail.html", nav="calls", call=call, events=events,
                  customer=customer, related=related, saved=saved, error=error)


@app.post("/calls/{call_id}/update")
async def call_update(request: Request, call_id: int, notes: str = Form(""),
                      disposition: str = Form(""), query_type: str = Form(""),
                      transcript: str = Form("")):
    require(request)
    call = db.get_call(call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call nahi mila")
    merged = {**call, "notes": notes or call.get("notes"),
              "transcript": transcript or call.get("transcript"),
              "disposition": disposition or call.get("disposition")}
    result = analytics.analyse_call(merged)
    if query_type:
        result["query_type"] = query_type
    db.update_call(
        call_id,
        notes=merged["notes"], transcript=merged["transcript"],
        disposition=merged["disposition"], query_type=result["query_type"],
        intent_score=result["intent_score"],
        summary=analytics.build_summary(merged, result["query_type"]),
    )
    return RedirectResponse(f"/calls/{call_id}?saved=1", status_code=303)


@app.post("/calls/{call_id}/transfer")
async def call_transfer(request: Request, call_id: int):
    require(request)
    call = db.get_call(call_id)
    if not call or not call.get("call_uuid"):
        raise HTTPException(status_code=404, detail="Call nahi mila")
    try:
        vobiz.transfer_call(
            call["call_uuid"],
            aleg_url=vobiz.webhook_url("/vobiz/transfer", call_uuid=call["call_uuid"]),
            legs="aleg",
        )
    except vobiz.VobizError as exc:
        return RedirectResponse(f"/calls/{call_id}?error={exc}", status_code=303)
    return RedirectResponse(f"/calls/{call_id}?saved=transfer", status_code=303)


# --------------------------------------------------------------------------
# outbound plan
# --------------------------------------------------------------------------

@app.get("/plan", response_class=HTMLResponse)
async def plan_page(request: Request, status: str = "", msg: str = "", error: str = ""):
    require(request)
    return render(request, "plan.html", nav="plan", items=outbound.list_items(status=status),
                  status=status, stats=outbound.stats(), msg=msg, error=error)


@app.post("/plan/generate")
async def plan_generate(request: Request, force: str = Form("")):
    require(request)
    result = outbound.generate(force=bool(force))
    return RedirectResponse(
        f"/plan?msg=Plan ready: {result['created']} items bane, {result['skipped']} skip hue",
        status_code=303,
    )


@app.post("/plan/{item_id}/status")
async def plan_status(request: Request, item_id: int, status: str = Form(...),
                      outcome: str = Form("")):
    require(request)
    if status not in outbound.PLAN_STATUSES:
        raise HTTPException(status_code=400, detail="Galat status")
    outbound.update_status(item_id, status, outcome)
    return RedirectResponse("/plan?msg=Status update ho gaya", status_code=303)


@app.post("/plan/{item_id}/call")
async def plan_call(request: Request, item_id: int):
    require(request)
    try:
        result = outbound.call_now(item_id)
    except (vobiz.VobizError, ValueError) as exc:
        return RedirectResponse(f"/plan?error={exc}", status_code=303)
    return RedirectResponse(
        f"/plan?msg=Call lag gaya ({fmt_phone(result['agent'])} se {fmt_phone(result['customer'])})",
        status_code=303,
    )


@app.get("/plan/export.csv")
async def plan_export(request: Request):
    require(request)
    rows = outbound.list_items(limit=5000)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["priority", "name", "phone", "query_type", "status", "reason",
                     "answer", "script", "attempts"])
    for row in rows:
        writer.writerow([row.get("priority"), row.get("name") or row.get("customer_name"),
                         fmt_phone(row.get("phone")), analytics.query_label(row.get("query_type")),
                         outbound.PLAN_STATUSES.get(row.get("status"), row.get("status")),
                         row.get("reason"), row.get("answer_text"),
                         (row.get("script") or "").replace("\n", " | "), row.get("attempts")])
    return Response(
        content=buffer.getvalue(), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=outbound-plan.csv"},
    )


# --------------------------------------------------------------------------
# knowledge base
# --------------------------------------------------------------------------

@app.get("/kb", response_class=HTMLResponse)
async def kb_page(request: Request, category: str = "", source: str = "", q: str = "",
                  msg: str = ""):
    require(request)
    return render(request, "kb.html", nav="kb", entries=kb.list_entries(category, source, q),
                  stats=kb.stats(), category=category, source=source, q=q, msg=msg,
                  sources=kb.SOURCES)


@app.post("/kb/add")
async def kb_add(request: Request, question: str = Form(""), answer: str = Form(""),
                 category: str = Form("general"), tags: str = Form("")):
    require(request)
    if answer.strip():
        kb.save_entry("manual", question.strip(), answer.strip(), category, tags)
    return RedirectResponse("/kb?msg=Entry save ho gayi", status_code=303)


@app.post("/kb/{entry_id}/update")
async def kb_update(request: Request, entry_id: int, question: str = Form(""),
                    answer: str = Form(""), category: str = Form("general"),
                    tags: str = Form("")):
    require(request)
    kb.update_entry(entry_id, question=question, answer=answer, category=category, tags=tags)
    return RedirectResponse("/kb?msg=Entry update ho gayi", status_code=303)


@app.post("/kb/{entry_id}/delete")
async def kb_delete(request: Request, entry_id: int):
    require(request)
    kb.delete_entry(entry_id)
    return RedirectResponse("/kb?msg=Entry hata di gayi", status_code=303)


@app.get("/import", response_class=HTMLResponse)
async def import_page(request: Request, report: str = "", error: str = ""):
    require(request)
    parsed = None
    if report:
        try:
            parsed = json.loads(report)
        except json.JSONDecodeError:
            parsed = None
    history = db.q("SELECT * FROM kb_imports ORDER BY id DESC LIMIT 15")
    return render(request, "import.html", nav="import", report=parsed, error=error,
                  history=history, sources=kb.SOURCES)


@app.post("/import")
async def import_submit(request: Request, source: str = Form("admin_app"),
                        file: UploadFile = File(...)):
    require(request)
    if source not in kb.SOURCES:
        raise HTTPException(status_code=400, detail="Galat source")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".csv", ".xlsx", ".xlsm", ".txt"}:
        return RedirectResponse(
            "/import?error=Sirf .csv ya .xlsx file chalegi", status_code=303)
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
        handle.write(await read_upload(file, limit=MAX_DOC_BYTES, label="import file"))
        temp_path = Path(handle.name)
    try:
        report = kb.import_file(temp_path, source, file.filename)
    except Exception as exc:  # surfaced to the user, not swallowed
        return RedirectResponse(f"/import?error={exc}", status_code=303)
    finally:
        temp_path.unlink(missing_ok=True)
    return RedirectResponse(f"/import?report={json.dumps(report)}", status_code=303)


@app.get("/summary", response_class=HTMLResponse)
async def summary_page(request: Request, days: int = 30):
    require(request)
    return render(request, "summary.html", nav="summary", summary=kb.master_summary(),
                  insights=analytics.insights(days), days=days,
                  stats=db.call_stats(days), plan=outbound.stats(),
                  breakdown=db.query_breakdown(days))


# --------------------------------------------------------------------------
# settings
# --------------------------------------------------------------------------

@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request, msg: str = "", error: str = ""):
    require(request)
    return render(request, "settings.html", nav="settings", msg=msg, error=error,
                  connectors={name: sync.get_connector(name) or {}
                              for name in ("kisan_app", "admin_app", "khatabook")},
                  sync_secret_set=bool(settings.sync_secret),
                  sync_stats=sync.stats(),
                  sync_urls={name: settings.base_url + path for name, path in (
                      ("enquiry", "/sync/enquiry"), ("ledger", "/sync/ledger"),
                      ("catalog", "/sync/catalog"))},
                  agents=db.agent_numbers(), backup=db.backup_number(),
                  greeting=db.greeting_text(),
                  outbound_mode=db.get_setting("outbound_mode", "agent_first"),
                  vobiz_ok=settings.vobiz_configured,
                  webhook_answer=vobiz.webhook_url("/vobiz/answer"),
                  webhook_hangup=vobiz.webhook_url("/vobiz/hangup"),
                  webhook_recording=vobiz.webhook_url("/vobiz/recording"))


@app.post("/settings")
async def settings_save(request: Request, agent_numbers: str = Form(""),
                        backup_number: str = Form(""), greeting_text: str = Form(""),
                        outbound_mode: str = Form("agent_first")):
    require(request)
    agents = [digits(n) for n in agent_numbers.replace("\n", ",").split(",") if digits(n)]
    db.set_setting_list("agent_numbers", agents)
    db.set_setting("backup_number", digits(backup_number))
    db.set_setting("greeting_text", greeting_text.strip())
    db.set_setting("outbound_mode", outbound_mode if outbound_mode in {"agent_first", "customer_first"} else "agent_first")
    return RedirectResponse("/settings?msg=Settings save ho gayi", status_code=303)


# --------------------------------------------------------------------------
# sync with Kisan app / Admin app / Khatabook
# --------------------------------------------------------------------------

@app.post("/sync/enquiry")
async def sync_enquiry(request: Request):
    """Kisan app ya admin app se naya enquiry (real-time)."""
    body = await request.body()
    sync.check_auth(request, body)
    try:
        data = json.loads(body or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="JSON body chahiye")
    if isinstance(data, list):
        results = [sync.ingest_enquiry(row) for row in data]
        return JSONResponse({"results": results})
    try:
        return JSONResponse(sync.ingest_enquiry(data))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/sync/ledger")
async def sync_ledger(request: Request):
    """Khatabook party + balance rows."""
    body = await request.body()
    sync.check_auth(request, body)
    data = json.loads(body or b"{}")
    # {"rows": [...]}, seedha list, ya Khatabook ka {entity, data} — sab chalte hain
    return JSONResponse(sync.ingest_ledger(data))


@app.post("/sync/catalog")
async def sync_catalog(request: Request):
    """Admin app ke plot/rate/availability rows."""
    body = await request.body()
    sync.check_auth(request, body)
    data = json.loads(body or b"{}")
    rows = data.get("rows") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise HTTPException(status_code=400, detail="rows array chahiye")
    return JSONResponse(sync.ingest_catalog(rows))


@app.post("/voice/sarvam")
async def voice_sarvam(request: Request):
    """Sarvam voice agent (Shubh ka direct number) ka real-time webhook."""
    body = await request.body()
    sync.check_auth(request, body)
    try:
        data = json.loads(body or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="JSON body chahiye")
    try:
        return JSONResponse(sync.ingest_sarvam_call(data))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/sync/event")
async def sync_event(request: Request):
    """Doosre app (Kisan / Admin / Khatabook) ka push hum tak aata hai."""
    body = await request.body()
    sync.check_auth(request, body)
    try:
        data = json.loads(body or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="JSON body chahiye")
    event = str(data.get("event") or "").strip()
    payload = data.get("payload") or {}
    source = str(data.get("from") or data.get("source") or "unknown")
    if not event:
        raise HTTPException(status_code=400, detail="event chahiye")
    sync.record_event(source, "event:" + event, str(payload.get("enquiry_id") or payload.get("queryId") or db.now_iso()), data)
    return JSONResponse({"ok": True, "event": event, "stored": True})


@app.get("/enquiries", response_class=HTMLResponse)
async def enquiries_page(request: Request, status: str = "", msg: str = "", error: str = ""):
    require(request)
    return render(request, "enquiries.html", nav="enquiries",
                  items=sync.list_enquiries(status), status=status,
                  sync_stats=sync.stats(), sources=sync.SOURCES, msg=msg, error=error)


@app.post("/enquiries/{enquiry_id}/answer")
async def enquiry_answer(request: Request, enquiry_id: int, answer: str = Form(""),
                         create_kb: str = Form("")):
    require(request)
    try:
        sync.set_answer(enquiry_id, answer, by="shubh", create_kb_entry=bool(create_kb))
    except ValueError as exc:
        return RedirectResponse(f"/enquiries?error={exc}", status_code=303)
    return RedirectResponse(
        "/enquiries?msg=Jawab save ho gaya, KB me juda aur outbound call queue me aa gaya",
        status_code=303,
    )


@app.post("/sync/flush")
async def sync_flush(request: Request):
    require(request)
    result = sync.flush_outbox()
    return RedirectResponse(
        f"/enquiries?msg=Pushed: {result['sent']} sent, {result['failed']} failed, "
        f"{result['skipped']} bina connector ke",
        status_code=303,
    )


@app.post("/settings/connectors")
async def settings_connectors(request: Request, kisan_url: str = Form(""),
                              kisan_token: str = Form(""), admin_url: str = Form(""),
                              admin_token: str = Form(""), khatabook_url: str = Form(""),
                              khatabook_token: str = Form("")):
    require(request)
    sync.save_connector("kisan_app", kisan_url, kisan_token)
    sync.save_connector("admin_app", admin_url, admin_token)
    sync.save_connector("khatabook", khatabook_url, khatabook_token)
    return RedirectResponse("/settings?msg=Connectors save ho gaye", status_code=303)


# --------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------

@app.get("/api/health")
async def health():
    stats = db.call_stats(1)
    errors = list(getattr(settings, "config_errors", []))
    return JSONResponse({
        "status": "ok" if not errors else "config_error",
        "config_ok": not errors,
        "config_errors": errors,
        "build": BUILD,
        "vobiz_configured": settings.vobiz_configured,
        "calls_today": stats["today"],
        "database": db.backend(),
        "database_ok": db.ping(),
        "calls_total": stats["total"],
    })


@app.get("/api/calls")
async def api_calls(request: Request, days: int = 30, status: str = "",
                    direction: str = "", limit: int = 100):
    """Mobile app (Flutter) ke liye JSON call list."""
    require(request)
    rows = db.list_calls(direction=direction, status=status, days=days, limit=limit)
    return JSONResponse({"count": len(rows), "calls": [
        {
            "id": r["id"],
            "direction": r["direction"],
            "from": fmt_phone(r["from_number"]),
            "to": fmt_phone(r["to_number"]),
            "status": r["status"],
            "query_type": r["query_type"],
            "query_label": analytics.query_label(r["query_type"]),
            "duration": r["duration"],
            "started_at": r["started_at"],
            "started_ist": db.to_ist(r["started_at"]),
            "recording_url": r["recording_url"],
            "summary": r["summary"],
        }
        for r in rows
    ]})


@app.get("/api/plan")
async def api_plan_list(request: Request, status: str = ""):
    require(request)
    rows = outbound.list_items(status=status, limit=500)
    return JSONResponse({"count": len(rows), "items": [
        {
            "id": r["id"],
            "name": r.get("customer_name") or r.get("name") or "",
            "phone": fmt_phone(r["phone"]),
            "priority": r["priority"],
            "query_type": r["query_type"],
            "query_label": analytics.query_label(r["query_type"]),
            "status": r["status"],
            "status_label": outbound.PLAN_STATUSES.get(r["status"], r["status"]),
            "origin": r.get("origin"),
            "answer": r.get("answer_text"),
            "script": r.get("script"),
            "attempts": r.get("attempts"),
            "reason": r.get("reason"),
        }
        for r in rows
    ]})


@app.post("/api/plan/{item_id}/status")
async def api_plan_status(request: Request, item_id: int, status: str = Form(...),
                          outcome: str = Form("")):
    require(request)
    if status not in outbound.PLAN_STATUSES:
        raise HTTPException(status_code=400, detail="Galat status")
    outbound.update_status(item_id, status, outcome)
    return JSONResponse({"ok": True, "id": item_id, "status": status})


@app.get("/api/enquiries")
async def api_enquiries(request: Request, status: str = "", group: str = "app"):
    """group=app -> kisaan/admin se aayi enquiries (default), group=call -> call se aayi, all -> sab."""
    require(request)
    rows = sync.list_enquiries(status, limit=200, group="" if group == "all" else group)
    return JSONResponse({"count": len(rows), "enquiries": [
        {
            "id": r["id"],
            "name": r.get("name") or "",
            "phone": fmt_phone(r["phone"]),
            "source": r["source"],
            "query": r.get("query_text"),
            "query_type": r["query_type"],
            "query_label": analytics.query_label(r["query_type"]),
            "status": r["status"],
            "answer": r.get("answer_text"),
            "answer_source": r.get("answer_source"),
            "created_ist": db.to_ist(r["created_at"]),
        }
        for r in rows
    ]})


@app.post("/api/enquiries/{enquiry_id}/answer")
async def api_enquiry_answer(request: Request, enquiry_id: int, answer: str = Form("")):
    require(request)
    try:
        result = sync.set_answer(enquiry_id, answer, by="shubh", create_kb_entry=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return JSONResponse({"ok": True, **result})


@app.get("/api/stats")
async def api_stats(request: Request, days: int = 30):
    require(request)
    return JSONResponse({
        "stats": db.call_stats(days),
        "query_types": db.query_breakdown(days),
        "plan": outbound.stats(),
        "kb": kb.stats(),
    })


@app.get("/api/plan.csv")
async def api_plan(request: Request):
    return await plan_export(request)


@app.get("/favicon.ico")
async def favicon():
    return Response(status_code=204)


@app.get("/robots.txt", response_class=PlainTextResponse)
async def robots():
    return "User-agent: *\nDisallow: /\n"
