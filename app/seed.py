"""Demo data: python -m app.seed

Creates a handful of calls, customers, knowledge base entries and plan items so
the dashboard can be shown before Vobiz is connected. Safe to run twice: it
skips seeding when calls already exist (pass --force to add again).
"""
from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta, timezone

from . import analytics, db, kb, outbound
from .config import digits, settings

DEMO_CALLS = [
    ("9876543210", "Ramesh Verma", "answered", 245,
     "Caller ne 40x60 plot ka rate poochha aur registry ka process bhi. Site visit ke liye interested hai.", "Interested"),
    ("9812345678", "Sunita Devi", "missed", 0, "", ""),
    ("9988776655", "Akhilesh Yadav", "answered", 132,
     "EMI aur loan ki baat hui, 6 month plan chahiye. Khatabook me balance pending hai.", "Follow-up later"),
    ("9765432109", "Mohd Irfan", "answered", 88,
     "Plot available hai ya nahi poochha, possession kab milegi.", "Interested"),
    ("9812345678", "Sunita Devi", "answered", 310,
     "Documents aur khatauni ki copy maangi, registry ki date fix karni hai.", "Site visit fixed"),
    ("9700112233", "Pooja Sharma", "missed", 0, "", ""),
    ("9700112233", "Pooja Sharma", "answered", 76,
     "Booking ka process aur token amount poochha.", "Interested"),
    ("9654321098", "", "no_answer", 0, "", ""),
    ("9555667788", "Deepak Singh", "answered", 405,
     "Site visit kar liya, ab final rate par discount maang raha hai.", "Price too high"),
    ("9444556677", "Anita Gupta", "answered", 60,
     "Gola Gaddi office ka address poochha, map bhejne ko kaha.", "Follow-up later"),
]

DEMO_KB = [
    ("price", "40x60 plot ka rate kya hai?", "40x60 (2400 sqft) plot ka current rate ₹1,850 per sqft hai, total approx ₹44.4 lakh. Corner plot par 5% extra.", "admin_app", "rate, plot, 40x60"),
    ("price", "Booking par discount milta hai?", "Full payment par 3% discount, 30 din me payment par 1.5% discount milta hai.", "admin_app", "discount, offer"),
    ("availability", "Kaunse plot available hain?", "Phase-2 me 15 plots available hain (30x50, 40x60, 50x80). Phase-1 fully sold out.", "admin_app", "availability, inventory"),
    ("location", "Site ka address kya hai?", "Site: RGT Gola Gaddi City, Main Highway Road, Gola Gaddi. Office se 4 km. Site visit daily 10 AM - 6 PM.", "admin_app", "site, address, location"),
    ("documents", "Registry aur documents ka process kya hai?", "Registry sub-registrar office me hoti hai. Documents: sale deed, khatauni, naksha, NOC. Registry 15 din me.", "call_app", "registry, documents, legal"),
    ("payment", "EMI ya loan ka option hai?", "SBI/HDFC se plot loan available hai (70% tak). Direct 6/12 month EMI plan bhi hai, 12% annual.", "admin_app", "emi, loan, finance"),
    ("booking", "Booking ke liye kitna token lagta hai?", "Booking token ₹51,000 hai, jo total amount me adjust ho jata hai. Booking form + Aadhaar copy chahiye.", "admin_app", "booking, token, advance"),
    ("complaint", "Payment ke baad receipt kab milti hai?", "Payment ke 24 ghante me WhatsApp par receipt bheji jaati hai. Na mile to office ko call karein.", "call_app", "receipt, complaint"),
    ("general", "Office timing kya hai?", "Office: Somvar se Shanivar, 10 AM se 7 PM. Ravivar closed.", "call_app", "timing, office"),
]


def seed(force: bool = False) -> dict:
    db.init_db()
    existing = db.q1("SELECT COUNT(*) AS n FROM calls") or {"n": 0}
    if existing["n"] and not force:
        return {"skipped": True, "calls": existing["n"]}

    for phone, name, *_ in DEMO_CALLS:
        db.upsert_customer(phone, name=name, source="demo")

    for entry in DEMO_KB:
        kb.save_entry(entry[3], entry[1], entry[2], entry[0], entry[4], priority=1)

    now = datetime.now(timezone.utc)
    for index, (phone, name, status, duration, notes, disposition) in enumerate(DEMO_CALLS):
        phone = digits(phone)
        started = now - timedelta(hours=random.randint(1, 240), minutes=random.randint(0, 59))
        call_uuid = f"demo-{index:03d}"
        direction = "outbound" if index == 4 and False else "inbound"
        db.ex(
            "INSERT INTO calls (call_uuid, direction, from_number, to_number, "
            "agent_name, agent_number, status, started_at, answered_at, ended_at, duration, "
            "notes, disposition, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (call_uuid) DO NOTHING",
            (call_uuid, direction, phone, settings.main_number, settings.agent_name,
             (db.agent_numbers() or ["919876543210"])[0], status,
             started.isoformat(timespec="seconds"),
             started.isoformat(timespec="seconds") if status == "answered" else None,
             (started + timedelta(seconds=duration)).isoformat(timespec="seconds"),
             duration, notes, disposition, db.now_iso(), db.now_iso()),
        )
        call = db.call_by_uuid(call_uuid)
        if call:
            result = analytics.analyse_call(call)
            db.update_call(call["id"], **result)
            db.refresh_customer(phone, result["query_type"], started.isoformat(timespec="seconds"))
            if status in {"missed", "no_answer"}:
                outbound.ensure_for_phone(phone)

    plan = outbound.generate()
    return {"skipped": False, "calls": len(DEMO_CALLS), "plan": plan}


if __name__ == "__main__":
    result = seed(force="--force" in sys.argv)
    print(result)
