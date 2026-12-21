"""Call se lead banana aur Lambda (admin app) me bhejna.

Shubh ke Samvaad call me agar kisan **anaaj bechne** ya **kharidne** ki baat kare,
to us call se lead banti hai aur Lambda ke `/leads` par push hoti hai — admin app ke
dashboard par leads count aur leads form me seedha dikh jati hai.

Detection: transcript keywords (bechna/kharidna) + crop + quintal.
Push: POST {LAMBDA_BASE_URL}/leads  (X-API-Key: VOICE_API_KEY)
Log: lead_sync table (status + response) — fail ho to dobara bheja ja sakta hai.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from . import db
from .config import settings

SELL_WORDS = ["bechna", "bech", "bechni", "bech diya", "sell", "bikri", "bikna", "mandi me lagana",
              "mandi mein lagana", "jama karana", "jama karwana", "tulai", "bechne"]
BUY_WORDS = ["kharidna", "kharid", "kharidni", "buy", "lena hai", "kharidna hai", "kharidne"]

CROPS = {
    "gehun": ["gehun", "gehu", "गेहूं", "गेहू", "wheat"],
    "dhan": ["dhan", "dhann", "धान", "paddy", "mansuri", "मंसूरी", "rupali", "रुपाली",
             "sonam", "सोनम", "mota dhan", "hybrid dhan", "mahin"],
    "makka": ["makka", "मक्का", "maize", "corn"],
    "arhar": ["arhar", "अरहर", "tur", "toor"],
    "chana": ["chana", "चना", "gram"],
    "sarso": ["sarso", "सरसों", "mustard"],
}

QTY_RE = re.compile(r"(\d{1,4}(?:\.\d{1,2})?)\s*(quintal|kintal|क्विंटल|कुंतल|qtl|bori|बोरी)?")


def detect(text: str) -> dict:
    """Transcript se intent/crop/quantity nikalo."""
    hay = (text or "").lower()
    if not hay.strip():
        return {"intent": "", "crop": "", "quantity": 0.0}

    intent = ""
    if any(w in hay for w in SELL_WORDS):
        intent = "sell"
    elif any(w in hay for w in BUY_WORDS):
        intent = "buy"
    if not intent:
        return {"intent": "", "crop": "", "quantity": 0.0}

    crop = ""
    for name, words in CROPS.items():
        if any(w in hay for w in words):
            crop = name
            break

    quantity = 0.0
    for match in QTY_RE.finditer(hay):
        unit = (match.group(2) or "").lower()
        value = float(match.group(1))
        if unit in ("quintal", "kintal", "क्विंटल", "कुंतल", "qtl"):
            quantity = value
            break
        if unit in ("bori", "बोरी") and value > 0:
            quantity = round(value * 0.5, 2)   # 1 bori ~ 0.5 quintal
        elif value >= 1 and quantity == 0:
            quantity = value

    return {"intent": intent, "crop": crop, "quantity": quantity}


def _log(call_id, mobile, intent, crop, quantity, status, response) -> None:
    stamp = db.now_iso()
    try:
        db.ex(
            "INSERT INTO lead_sync (call_id, mobile, intent, crop, quantity, status, response, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (call_id, mobile, intent, crop, quantity, status, str(response)[:500], stamp),
        )
    except Exception:
        pass


def push(payload: dict) -> tuple[int, str]:
    base = (settings.lambda_base_url or "").rstrip("/")
    if not base:
        return 0, "LAMBDA_BASE_URL set nahi hai"
    url = base + "/leads"
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST")
    request.add_header("Content-Type", "application/json")
    if settings.voice_api_key:
        request.add_header("X-API-Key", settings.voice_api_key)
        request.add_header("X-Voice-Key", settings.voice_api_key)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except Exception as exc:
        return 0, repr(exc)[:200]


def handle_call(call: dict, transcript: str | None = None) -> dict:
    """Ek call se lead banao (agar buy/sell baat ho) aur Lambda par bhejo."""
    text = transcript if transcript is not None else (call.get("transcript") or "")
    info = detect(text)
    if not info["intent"]:
        return {"created": False, "reason": "buy/sell baat nahi mili"}

    mobile = str(call.get("from_number") or "").replace("+", "")
    mobile = re.sub(r"\D", "", mobile)[-10:]
    if len(mobile) != 10:
        return {"created": False, "reason": "mobile sahi nahi"}

    name = (call.get("customer_name") or call.get("name") or "").strip()
    payload = {
        "callerName": name or ("Kisan " + mobile[-4:]),
        "mobile": mobile,
        "crop": info["crop"] or "dhan",
        "quantityQuintal": info["quantity"] or 1,
        "source": "sarvam_call",
        "intent": info["intent"],
        "callId": call.get("id"),
        "note": (text or "")[:300],
    }
    code, body = push(payload)
    status = "sent" if 200 <= code < 300 else "failed"
    _log(call.get("id"), mobile, info["intent"], info["crop"], info["quantity"], status, f"{code} {body}")
    return {"created": status == "sent", "intent": info["intent"], "crop": info["crop"],
            "quantity": info["quantity"], "status": code, "response": body[:200],
            "payload": payload}
