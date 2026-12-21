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

if getattr(sys, "frozen", False):
    # PyInstaller exe: files _MEIPASS me nikalte hain
    BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    BASE_DIR = Path(__file__).resolve().parent
STATIC = BASE_DIR / "static"
BACKEND = os.environ.get("RGT_BACKEND", "https://rgt-call-manager.onrender.com").rstrip("/")
PORT = int(os.environ.get("RGT_PORT", "8770"))

app = FastAPI(title="RGT Call Manager Console", docs_url=None, redoc_url=None)

# cookie jar: backend ka session cookie console ke paas rehta hai
COOKIE: dict[str, str] = {}
LAST_ERROR = ""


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

    if COOKIE.get("value"):
        headers["Cookie"] = COOKIE["value"]

    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            for key in ("set-cookie",):
                raw = response.headers.get(key)
                if raw:
                    COOKIE["value"] = raw.split(";")[0]
            return response.status, response.read(), response.headers.get("content-type", "application/json")
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        for key in ("set-cookie",):
            header = exc.headers.get(key) if exc.headers else None
            if header:
                COOKIE["value"] = header.split(";")[0]
        return exc.code, raw, "application/json"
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
        "logged_in": bool(COOKIE.get("value")),
        "host": socket.gethostname(),
        "last_error": LAST_ERROR,
        "port": PORT,
        "features": [
            "local_file_picker", "csv_export", "print_view", "auto_refresh",
            "keyboard_shortcuts", "offline_cache", "tray_optional",
        ],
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
    """Local file ko backend par bhejna (KB PDF / audio)."""
    form = await request.form()
    upload = form.get("file")
    if not isinstance(upload, UploadFile):
        return JSONResponse({"ok": False, "error": "file chahiye"}, status_code=400)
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


def _open_browser():
    time.sleep(1.2)
    try:
        webbrowser.open(f"http://127.0.0.1:{PORT}/")
    except Exception:
        pass


if __name__ == "__main__":
    import uvicorn

    threading.Thread(target=_open_browser, daemon=True).start()
    print(f"RGT Call Manager Console -> http://127.0.0.1:{PORT}  (backend: {BACKEND})")
    if getattr(sys, "frozen", False):
        # exe: window chhupi rehti hai, sirf browser dikhta hai
        try:
            uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="critical")
        except Exception:
            pass
    else:
        uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
