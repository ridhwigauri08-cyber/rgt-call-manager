"""Call analysis: query classification, summaries and business insights.

Everything here is rule based so it works with no external service. When a
transcript is present (Vobiz auto-transcription or a manual paste) it is
classified too, otherwise the agent's notes and the call outcome are used.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from . import db
from .config import fmt_phone

QUERY_TYPES: dict[str, dict] = {
    "price": {
        "label": "Price / Rate",
        "keywords": ["price", "rate", "kitna", "kitne", "cost", "kimat", "keemat",
                     "budget", "per sq", "sqft rate", "amount kya", "charge", "mehnga",
                     "sasta", "discount", "offer"],
        "next_step": "best price aur current offer",
    },
    "availability": {
        "label": "Availability / Inventory",
        "keywords": ["available", "availability", "khaali", "khali", "vacant", "left",
                     "bacha", "stock", "plot hai", "ready", "possession", "inventory"],
        "next_step": "available plots ki list",
    },
    "location": {
        "label": "Location / Site Visit",
        "keywords": ["location", "kahan", "kaha", "address", "site", "visit", "dekhna",
                     "pahunch", "map", "direction", "highway", "road", "dukan", "office"],
        "next_step": "site visit ka time",
    },
    "documents": {
        "label": "Documents / Registry",
        "keywords": ["document", "registry", "registri", "kagaz", "kagaj", "papers",
                     "title", "khata", "khasra", "namantaran", "dakhil", "sale deed",
                     "agreement", "noc", "approval", "rera", "legal"],
        "next_step": "documents aur registry process",
    },
    "payment": {
        "label": "Payment / EMI",
        "keywords": ["emi", "loan", "finance", "kist", "installment", "instalment",
                     "payment", "paise", "transfer", "upi", "cheque", "bank", "interest",
                     "byaj", "down payment", "advance", "pending", "baaki", "baki",
                     "receipt"],
        "next_step": "payment plan aur EMI option",
    },
    "booking": {
        "label": "Booking / Advance",
        "keywords": ["booking", "book", "token", "advance", "reserve", "confirm",
                     "kra dijiye", "final", "deal", "register kar"],
        "next_step": "booking process",
    },
    "complaint": {
        "label": "Complaint / Follow-up",
        "keywords": ["complaint", "shikayat", "problem", "issue", "late", "delay",
                     "nahi mila", "refund", "galti", "kharab", "dikkat"],
        "next_step": "aapki problem ka solution",
    },
    "callback": {
        "label": "Callback Request",
        "keywords": ["call back", "callback", "baad me", "phone karna", "baat karna",
                     "milna hai", "dobara call", "wapas call"],
        "next_step": "callback timing",
    },
    "general": {
        "label": "General Enquiry",
        "keywords": [],
        "next_step": "aapki enquiry",
    },
}

# Barabar score hone par specific topic jeete ("payment" > "kitna").
TYPE_ORDER = ["booking", "documents", "payment", "complaint", "location",
              "availability", "callback", "price", "general"]

HIGH_INTENT = {"booking", "payment", "location", "documents"}

STATUS_LABELS = {
    "ringing": "Ringing",
    "answered": "Answered",
    "completed": "Completed",
    "missed": "Missed",
    "no_answer": "No answer",
    "failed": "Failed",
    "busy": "Busy",
}

DISPOSITIONS = [
    "Interested", "Site visit fixed", "Booking done", "Follow-up later",
    "Not interested", "Wrong number", "Price too high", "No response",
]


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower())


def classify(text: str) -> tuple[str, int]:
    """Return (query_type, confidence 0-100) for a block of call text."""
    haystack = _normalise(text)
    if not haystack:
        return "general", 0
    scores: dict[str, float] = {}
    for key, meta in QUERY_TYPES.items():
        score = 0.0
        for kw in meta["keywords"]:
            if kw in haystack:
                # Lamba/specific keyword zyada weight: "payment" > "kitna"
                score += 1.0 + (1.0 if len(kw.split()) > 1 else 0.0)
                if len(kw) > 7:
                    score += 0.5
        if score:
            scores[key] = score
    if not scores:
        return "general", 0
    best = max(scores, key=lambda k: (scores[k], -TYPE_ORDER.index(k)))
    total = sum(scores.values()) or 1
    return best, min(100, round(scores[best] * 100 / total) + 15)


def query_label(key: str | None) -> str:
    return QUERY_TYPES.get(key or "general", QUERY_TYPES["general"])["label"]


def next_step_for(key: str | None) -> str:
    return QUERY_TYPES.get(key or "general", QUERY_TYPES["general"])["next_step"]


def call_text(call: dict) -> str:
    """Only what was actually said/written — never the generated summary."""
    return " ".join(
        str(call.get(field) or "")
        for field in ("transcript", "notes", "disposition")
    )


def analyse_call(call: dict) -> dict:
    """Fill query_type / intent_score / summary on a call row (does not save)."""
    text = call_text(call)
    query_type, confidence = classify(text)
    if query_type == "general" and call.get("query_type"):
        query_type = call["query_type"]
    intent = confidence
    if call.get("status") in {"missed", "no_answer", "failed"}:
        intent = max(intent, 60)
    if query_type in HIGH_INTENT:
        intent = min(100, intent + 15)
    return {
        "query_type": query_type,
        "intent_score": intent,
        "summary": call.get("summary") or build_summary(call, query_type),
    }


def build_summary(call: dict, query_type: str | None = None) -> str:
    """One-line summary of the call in plain language."""
    query_type = query_type or call.get("query_type") or "general"
    parts: list[str] = []
    direction = call.get("direction") or "inbound"
    who = fmt_phone(call.get("from_number")) if direction == "inbound" else fmt_phone(call.get("to_number"))
    if call.get("status") in {"missed", "no_answer", "failed"}:
        parts.append(f"{who} ka call {call.get('agent_name') or 'team'} tak nahi pahuncha")
    else:
        parts.append(f"{who} se baat hui")
    parts.append(f"topic: {query_label(query_type)}")
    if call.get("duration"):
        parts.append(f"duration {db.fmt_duration(call['duration'])}")
    if call.get("disposition"):
        parts.append(f"outcome: {call['disposition']}")
    if call.get("transcript"):
        snippet = re.sub(r"\s+", " ", call["transcript"]).strip()[:140]
        parts.append(f'"{snippet}…"')
    return " · ".join(parts)


def reanalyse_all() -> int:
    """Re-run classification over every stored call."""
    rows = db.q("SELECT * FROM calls")
    for row in rows:
        result = analyse_call(row)
        db.update_call(row["id"], **result)
    return len(rows)


def insights(days: int = 30) -> list[str]:
    """Plain-language observations for the dashboard and master brief."""
    stats = db.call_stats(days)
    lines: list[str] = []
    if stats["total"]:
        lines.append(
            f"Pichhle {days} din me {stats['total']} inbound calls aaye, "
            f"{stats['answered']} answer hue ({stats['answer_rate']}%), "
            f"{stats['missed']} miss/abandon hue."
        )
        if stats["answer_rate"] < 70:
            lines.append(
                "Answer rate 70% se neeche hai — Shubh ke number par backup number "
                "ya calling window badhane ki zarurat hai."
            )
    breakdown = db.query_breakdown(days)
    if breakdown:
        top = breakdown[0]
        lines.append(
            f"Sabse zyada poochha gaya topic: {query_label(top['query_type'])} "
            f"({top['n']} calls, {top['pct']}%)."
        )
    repeat = db.q(
        "SELECT COUNT(*) AS n FROM customers WHERE call_count >= 2"
    )
    if repeat and repeat[0]["n"]:
        lines.append(
            f"{repeat[0]['n']} customers ne 2 ya zyada baar call kiya — inko priority "
            "outbound list me rakha gaya hai."
        )
    hours = db.hourly_breakdown(days)
    peak = max(hours, key=lambda h: h["n"]) if hours else None
    if peak and peak["n"]:
        lines.append(
            f"Peak calling hour {peak['hour']:02d}:00–{(peak['hour'] + 1) % 24:02d}:00 IST "
            f"({peak['n']} calls) — outbound calls is window ke bahar karein."
        )
    pending = db.q1(
        "SELECT COUNT(*) AS n FROM plan_items WHERE status IN ('pending', 'callback', 'no_answer')"
    )
    if pending and pending["n"]:
        lines.append(f"{pending['n']} outbound follow-ups pending hain.")
    if not lines:
        lines.append("Abhi koi call data nahi hai — Vobiz webhook connect karke calls aane ka intezaar hai.")
    return lines


def window_start(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
