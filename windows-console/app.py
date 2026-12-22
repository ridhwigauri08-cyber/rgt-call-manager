"""
RGT Call Manager — Windows Console
==================================
Local desktop console jo Render par chal rahe backend se baat karta hai.
Windows par run.bat se chalta hai, browser me poora console khulta hai.

Kyun yeh:
  - Android app "view anywhere" ke liye hai; yeh console daily kaam ke liye hai.
  - Windows ki freedom: local file access (PDF/CSV/audio picker), CSV export,
    print, keyboard shortcuts, auto-refresh, multi-window, offline cache,
    system tray + notifications (optional packages ho to).

Run:
    python app.py            -> http://127.0.0.1:8770
Env:
    RGT_BACKEND=https://rgt-call-manager.onrender.com
"""
from __future__ import annotations

import csv
import http.cookiejar
import io
import json
import os
import platform
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

def _find_static() -> Path:
    """UI files kahan hain — exe, onefile, source, sab case cover."""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "static")
    exe_dir = Path(sys.executable).resolve().parent
    candidates += [exe_dir / "static", exe_dir / "_internal" / "static",
                   Path.cwd() / "static", Path(__file__).resolve().parent / "static"]
    for path in candidates:
        if (path / "index.html").exists():
            return path
    return candidates[0]


BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent)) \
    if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
STATIC = _find_static()
BACKEND = os.environ.get("RGT_BACKEND", "https://rgt-call-manager.onrender.com").rstrip("/")
PORT = int(os.environ.get("RGT_PORT", "8770"))

LOG_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "RGTConsole"
LOG_FILE = LOG_DIR / "console.log"


def log(msg: str) -> None:
    """Har startup line file me — exe crash ho to wajah yahan milegi."""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with LOG_FILE.open("a", encoding="utf-8") as handle:
            handle.write(f"[{stamp}] {msg}\n")
    except Exception:
        pass


def fatal(message: str) -> None:
    """Error ko screen par dikhao (exe me console nahi hota)."""
    log("FATAL: " + message)
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            0, f"{message}\n\nLog: {LOG_FILE}", "RGT Console — error", 0x10)
    except Exception:
        print(message)


def free_port(start: int) -> int:
    """8770 busy ho to agla port."""
    for port in range(start, start + 12):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return start

app = FastAPI(title="RGT Call Manager Console", docs_url=None, redoc_url=None)

# cookie jar: backend ka session cookie console ke paas rehta hai.
# CookieJar zaroori hai — login 303 redirect deta hai aur urllib redirect ke
# beech wala Set-Cookie chhod deta hai; cookiejar use pakad leta hai.
JAR = http.cookiejar.CookieJar()
OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(JAR))
LAST_ERROR = ""


def cookie_count() -> int:
    return len(JAR)


# ------------------------------------------------------------------ helpers
def backend_call(method: str, path: str, body: dict | None = None,
                 form: dict | None = None, timeout: float = 45.0,
                 files: dict | None = None) -> tuple[int, bytes, str]:
    """Backend par request. (status, bytes, content_type)"""
    global LAST_ERROR
    url = BACKEND + path
    headers = {}
    data = None

    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"

    if files:
        boundary = "----rgtconsole" + str(int(time.time() * 1000))
        parts = []
        for name, value in (form or {}).items():
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode())
        for name, (filename, content) in files.items():
            parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{filename}\"\r\n"
                f"Content-Type: application/octet-stream\r\n\r\n".encode() + content + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        data = b"".join(parts)
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"

    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        # OPENER cookiejar ke saath — redirect ke beech ke Set-Cookie bhi pakadta hai
        with OPENER.open(request, timeout=timeout) as response:
            return response.status, response.read(), response.headers.get("content-type", "application/json")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), "application/json"
    except Exception as exc:
        LAST_ERROR = repr(exc)[:300]
        return 0, json.dumps({"ok": False, "error": f"backend se baat nahi hui: {LAST_ERROR}"}).encode(), "application/json"


# ------------------------------------------------------------------ proxy
@app.api_route("/api/{path:path}", methods=["GET", "POST", "PATCH", "DELETE"])
async def proxy(path: str, request: Request):
    query = request.url.query
    full = f"/api/{path}" + (f"?{query}" if query else "")
    raw = await request.body()
    ctype = request.headers.get("content-type", "")

    if raw and "application/json" in ctype:
        try:
            body = json.loads(raw)
            status, data, ctype = backend_call(request.method, full, body=body)
        except json.JSONDecodeError:
            status, data, ctype = backend_call(request.method, full)
    elif raw and "x-www-form-urlencoded" in ctype:
        form = dict(urllib.parse.parse_qsl(raw.decode("utf-8", "replace")))
        status, data, ctype = backend_call(request.method, full, form=form)
    else:
        status, data, ctype = backend_call(request.method, full)

    return Response(content=data, status_code=status or 502, media_type=ctype)


# ------------------------------------------------------------------ local
@app.get("/local/info")
def local_info():
    return {
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "backend": BACKEND,
        "logged_in": cookie_count() > 0,
        "host": socket.gethostname(),
        "last_error": LAST_ERROR,
        "port": PORT,
        "features": [
            "local_file_picker", "csv_export", "print_view", "auto_refresh",
            "keyboard_shortcuts", "offline_cache", "tray_optional",
        ],
    }


@app.post("/local/login")
async def local_login(request: Request):
    """Backend ka asli login (/login, form-encoded) — cookie console ke paas rehta hai."""
    form = await request.form()
    username = str(form.get("username") or "").strip()
    password = str(form.get("password") or "")
    if not username:
        return JSONResponse({"ok": False, "error": "username chahiye"}, status_code=400)

    status, data, _ = backend_call("POST", "/login",
                                   form={"username": username, "password": password})
    # backend 303 (redirect) par Set-Cookie bhejta hai; cookiejar usse pakad leta hai
    if cookie_count() > 0:
        return {"ok": True, "user": username, "cookies": cookie_count()}
    if status in (200, 302, 303):
        return JSONResponse({"ok": False, "error": "cookie nahi mili — backend check karein",
                             "status": status}, status_code=401)
    return JSONResponse({"ok": False, "error": f"login fail (HTTP {status})",
                         "detail": data.decode("utf-8", "replace")[:200]}, status_code=401)


@app.post("/local/logout")
def local_logout():
    JAR.clear()
    return {"ok": True}


@app.get("/local/ping")
def local_ping():
    """Backend reachable hai ya nahi — login screen ka status light isi se chalta hai."""
    watch = time.time()
    status, data, _ = backend_call("GET", "/api/health", timeout=12.0)
    ms = int((time.time() - watch) * 1000)
    ok = status == 200
    return {
        "ok": ok,
        "status": status,
        "ms": ms,
        "backend": BACKEND,
        "logged_in": cookie_count() > 0,
        "level": "green" if ok and ms < 2500 else ("yellow" if ok else "red"),
        "body": (data.decode("utf-8", "replace")[:200] if ok else ""),
    }


@app.post("/local/pick-file")
def pick_file(mode: str = Form("any")):
    """Windows ka native file dialog (tkinter se)."""
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        if mode == "pdf":
            path = filedialog.askopenfilename(title="PDF chunein",
                                              filetypes=[("PDF", "*.pdf"), ("Sab", "*.*")])
        elif mode == "audio":
            path = filedialog.askopenfilename(
                title="Audio chunein",
                filetypes=[("Audio", "*.mp3 *.wav *.m4a *.ogg"), ("Sab", "*.*")])
        elif mode == "csv":
            path = filedialog.askopenfilename(
                title="CSV/XLSX chunein",
                filetypes=[("CSV/XLSX", "*.csv *.xlsx"), ("Sab", "*.*")])
        else:
            path = filedialog.askopenfilename(title="File chunein")
        root.destroy()
        return {"ok": bool(path), "path": path or ""}
    except Exception as exc:
        return {"ok": False, "error": f"file dialog nahi khula: {exc}"[:200]}


@app.post("/local/upload/{kind}")
async def local_upload(kind: str, request: Request):
    """Local file ko backend par bhejna (KB PDF/CSV / audio).

    Do tareeke: `path` (Windows ka local path, console khud padhta hai) ya
    `file` (browser upload).
    """
    form = await request.form()
    path_value = str(form.get("path") or "").strip()
    content = b""
    name = ""

    if path_value:
        candidate = Path(path_value)
        if not candidate.is_file():
            return JSONResponse({"ok": False, "error": f"file nahi mili: {path_value}"}, status_code=400)
        content = candidate.read_bytes()
        name = candidate.name
    else:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            return JSONResponse({"ok": False, "error": "path ya file chahiye"}, status_code=400)
        content = await upload.read()
        name = upload.filename or "upload.bin"

    if kind == "kb-pdf":
        path = "/api/kb/train/pdf"
        files = {"file": (name, content)}
        form_fields = {"title": name}
    elif kind == "kb-csv":
        path = "/api/kb/upload"
        files = {"file": (name, content)}
        form_fields = {"source": "console"}
    elif kind == "audio":
        path = "/api/audio"
        files = {"file": (name, content)}
        form_fields = {"phone": str(form.get("phone") or "")}
    else:
        return JSONResponse({"ok": False, "error": "unknown kind"}, status_code=400)

    status, data, ctype = backend_call("POST", path, form=form_fields, files=files, timeout=180)
    return Response(content=data, status_code=status or 502, media_type=ctype)


@app.get("/local/export/{what}.csv")
def export_csv(what: str):
    """Calls / enquiries / plan ko CSV me (Windows me seedha Excel me khulega)."""
    mapping = {
        "calls": "/api/calls?days=30",
        "enquiries": "/api/enquiries?group=app",
        "plan": "/api/plan",
    }
    path = mapping.get(what)
    if not path:
        return JSONResponse({"ok": False, "error": "unknown export"}, status_code=404)

    status, data, _ = backend_call("GET", path)
    if status != 200:
        return JSONResponse({"ok": False, "error": "backend fail"}, status_code=502)

    payload = json.loads(data)
    rows = payload.get("calls") or payload.get("enquiries") or payload.get("items") or []
    buffer = io.StringIO()
    if rows:
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    else:
        buffer.write("no data\n")

    filename = f"rgt-{what}-{time.strftime('%Y%m%d-%H%M')}.csv"
    return StreamingResponse(io.BytesIO(buffer.getvalue().encode("utf-8-sig")),
                             media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC / "index.html").read_text(encoding="utf-8")


app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")



def _say(text: str) -> None:
    """Console me turant dikhe (frozen exe me buffer nahi)."""
    log(text)
    try:
        print(text, flush=True)
    except Exception:
        pass


def _wait_port(port: int, timeout: float = 30.0) -> bool:
    """Server actually sun raha hai? — tab hi browser kholenge."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(1.0)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.5)
    return False


def main() -> None:
    global PORT
    _say(f"start: frozen={getattr(sys, 'frozen', False)} backend={BACKEND}")
    _say(f"static resolved: {STATIC} (index.html={(STATIC / 'index.html').exists()})")

    if not (STATIC / "index.html").exists():
        fatal(f"UI files nahi mile. Dhoonda: {STATIC}")
        return

    try:
        import uvicorn
        import uvicorn.logging  # noqa: F401
    except Exception as exc:
        fatal(f"uvicorn load nahi hua: {exc!r}")
        return

    PORT = free_port(PORT)
    url = f"http://127.0.0.1:{PORT}"
    _say(f"server start ho raha hai -> {url}")

    config = uvicorn.Config(app, host="127.0.0.1", port=PORT,
                            log_config=None, access_log=False, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    # server pehle up hona chahiye, tab browser — warna blank page dikhta hai
    if _wait_port(PORT, 30.0):
        _say(f"server up: {url}")
        opened = False
        for attempt in range(3):
            try:
                webbrowser.open(url)
                opened = True
                break
            except Exception as exc:
                _say(f"browser open fail ({attempt+1}): {exc!r}")
                time.sleep(1.0)
        if not opened:
            fatal(f"Browser khud nahi khula. Yeh URL kholein:\n{url}")
    else:
        fatal(f"Server 30 second me start nahi hua.\nLog: {LOG_FILE}\nPort: {PORT}")

    # server chalta rahe
    while thread.is_alive():
        time.sleep(1.0)
    _say("server band hua (normal)")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:   # kabhi bhi chup-chaap crash na ho
        import traceback
        log(traceback.format_exc())
        fatal(f"unexpected error: {exc!r}")
