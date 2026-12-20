"""Knowledge base: import from admin app / Khatabook / call app, search, and the
single-page master summary that merges everything into one brief.

Supported uploads: .csv (comma or semicolon) and .xlsx (first sheet).
Columns are detected by header name, so the exports need no renaming.
"""
from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

from . import db
from .analytics import QUERY_TYPES, query_label
from .config import digits

SOURCES = {
    "admin_app": "RGT Admin App",
    "khatabook": "Khatabook",
    "call_app": "Call Management App",
    "manual": "Manual entry",
}

COLUMN_SYNONYMS = {
    "question": ["question", "query", "sawal", "faq", "topic", "title", "subject",
                 "issue", "heading", "particular", "particulars"],
    "answer": ["answer", "reply", "jawab", "detail", "details", "description",
               "solution", "policy", "value", "content", "note", "notes", "remark",
               "remarks", "text", "information"],
    "category": ["category", "type", "section", "group", "product", "product type",
                 "plot type", "service", "department", "head"],
    "tags": ["tags", "tag", "keywords", "keyword", "label", "labels"],
    "name": ["name", "party", "party name", "customer", "customer name", "client",
             "buyer", "seller", "account", "account name", "contact name"],
    "phone": ["phone", "mobile", "number", "contact", "phone number", "mobile number",
              "contact no", "mobile no", "whatsapp", "phone no"],
    "amount": ["amount", "balance", "outstanding", "due", "closing balance", "total",
               "price", "rate", "value inr", "balance amount"],
    "date": ["date", "entry date", "created", "created at", "time"],
}

CATEGORY_HINTS = {
    "price": ["price", "rate", "cost", "pricing"],
    "availability": ["availability", "inventory", "stock", "plot", "unit"],
    "location": ["location", "site", "address", "visit", "map"],
    "documents": ["document", "registry", "legal", "paper", "rera", "approval"],
    "payment": ["payment", "emi", "loan", "finance", "installment", "ledger", "balance"],
    "booking": ["booking", "advance", "token", "reservation"],
    "complaint": ["complaint", "issue", "support", "grievance"],
    "callback": ["callback", "follow up", "followup"],
    "general": ["general", "other", "misc", "info"],
}


# --------------------------------------------------------------------------
# reading files
# --------------------------------------------------------------------------

def _clean(value) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "null", "-"} else text


def _read_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook

        wb = load_workbook(filename=str(path), read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        rows = [[_clean(c) for c in row] for row in ws.iter_rows(values_only=True)]
        wb.close()
    else:
        raw = path.read_bytes()
        for encoding in ("utf-8-sig", "utf-16", "latin-1"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError("File ka encoding samajh nahi aaya (UTF-8 me save karein).")
        sample = text[:4096]
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        if "\t" in sample and sample.count("\t") > sample.count(delimiter):
            delimiter = "\t"
        rows = [[_clean(c) for c in row] for row in csv.reader(io.StringIO(text), delimiter=delimiter)]
    rows = [r for r in rows if any(c for c in r)]
    if not rows:
        return [], []
    headers = [h.strip() for h in rows[0]]
    return headers, rows[1:]


def _map_columns(headers: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for field, names in COLUMN_SYNONYMS.items():
        for idx, raw_header in enumerate(headers):
            header = raw_header.lower()
            if any(name == header or (name in header and len(header) < len(name) + 12)
                   for name in names):
                mapping.setdefault(field, idx)
                break
    return mapping


def _guess_category(text: str, fallback: str = "general") -> str:
    lowered = (text or "").lower()
    for key, hints in CATEGORY_HINTS.items():
        if any(h in lowered for h in hints):
            return key
    return fallback


def _amount(value: str) -> float | None:
    if not value:
        return None
    cleaned = re.sub(r"[^0-9.\-]", "", str(value))
    try:
        return float(cleaned)
    except ValueError:
        return None


# --------------------------------------------------------------------------
# writing
# --------------------------------------------------------------------------

def save_entry(source: str, question: str, answer: str, category: str = "general",
               tags: str = "", priority: int = 0, meta: dict | None = None) -> int:
    stamp = db.now_iso()
    return db.ex(
        "INSERT INTO kb_entries (source, category, question, answer, tags, priority, "
        "active, created_at, updated_at, meta) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)",
        (source, category or "general", question, answer, tags, priority, stamp, stamp,
         json.dumps(meta or {}, ensure_ascii=False)),
    )


def update_entry(entry_id: int, **fields) -> None:
    allowed = {"question", "answer", "category", "tags", "priority", "active", "source"}
    clean = {k: v for k, v in fields.items() if k in allowed}
    if not clean:
        return
    clean["updated_at"] = db.now_iso()
    sets = ", ".join(f"{k} = ?" for k in clean)
    db.ex(f"UPDATE kb_entries SET {sets} WHERE id = ?", tuple(clean.values()) + (entry_id,))


def delete_entry(entry_id: int) -> None:
    db.ex("DELETE FROM kb_entries WHERE id = ?", (entry_id,))


def import_file(path: Path, source: str, filename: str | None = None) -> dict:
    """Import one export file and return a report of what was written."""
    headers, rows = _read_rows(path)
    report = {
        "source": source,
        "source_label": SOURCES.get(source, source),
        "filename": filename or path.name,
        "rows": len(rows),
        "kb_added": 0,
        "customers": 0,
        "ledger": 0,
        "skipped": 0,
        "columns": {},
        "notes": [],
    }
    if not headers:
        report["notes"].append("File khaali hai — koi row nahi mili.")
        _log_import(report)
        return report

    mapping = _map_columns(headers)
    report["columns"] = {k: headers[v] for k, v in mapping.items()}
    if not mapping:
        report["notes"].append(
            "Columns pehchane nahi gaye. Header me question/answer, name/phone ya "
            "amount/balance jaise naam hone chahiye."
        )
        _log_import(report)
        return report

    for row in rows:
        def cell(field: str) -> str:
            idx = mapping.get(field)
            return row[idx] if idx is not None and idx < len(row) else ""

        question = cell("question")
        answer = cell("answer")
        name = cell("name")
        phone = cell("phone")
        amount = _amount(cell("amount"))
        category_raw = cell("category")
        tags = cell("tags")
        category = _guess_category(f"{category_raw} {question} {tags}",
                                   _guess_category(answer))

        wrote = False
        if answer or question:
            text = answer or question
            save_entry(
                source=source,
                question=question or (text[:90] + ("…" if len(text) > 90 else "")),
                answer=answer or question,
                category=category,
                tags=tags or category_raw,
                meta={"row": row[:12]},
            )
            report["kb_added"] += 1
            wrote = True

        if phone:
            db.upsert_customer(phone, name=name, source=source,
                               outstanding=amount if amount is not None else None)
            report["customers"] += 1
            wrote = True

        if amount is not None and (name or phone):
            db.ex(
                "INSERT INTO ledger (source, party_name, phone, amount, entry_type, note, "
                "imported_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (source, name, digits(phone), amount, category_raw or "ledger",
                 (answer or "")[:200], db.now_iso()),
            )
            report["ledger"] += 1
            wrote = True

        if not wrote:
            report["skipped"] += 1

    _log_import(report)
    return report


def _log_import(report: dict) -> None:
    note = "; ".join(report.get("notes") or [])
    db.ex(
        "INSERT INTO kb_imports (source, filename, rows, note, imported_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (report["source"], report["filename"], report["rows"], note, db.now_iso()),
    )


# --------------------------------------------------------------------------
# search
# --------------------------------------------------------------------------

STOPWORDS = {"hai", "ka", "ki", "ke", "ko", "me", "mein", "se", "par", "aur", "the",
             "a", "an", "of", "for", "is", "to", "kya", "hoon", "hu", "tak", "nahi",
             "hua", "hui", "bhi", "call", "kijiye", "karna", "kar", "raha", "rahi"}


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9\u0900-\u097F]+", (text or "").lower())
    return {w for w in words if len(w) > 2 and w not in STOPWORDS}


def match(text: str, query_type: str = "", limit: int = 3) -> list[dict]:
    """Rank knowledge base entries against call text / query type."""
    entries = db.q("SELECT * FROM kb_entries WHERE active = 1")
    if not entries:
        return []
    wanted = _tokens(text)
    scored = []
    for entry in entries:
        haystack = " ".join(
            str(entry.get(f) or "") for f in ("question", "answer", "tags", "category")
        )
        overlap = len(wanted & _tokens(haystack))
        relevance = overlap * 10
        if query_type and query_type != "general" and entry.get("category") == query_type:
            relevance += 25
        if query_type and query_type in (entry.get("tags") or "").lower():
            relevance += 10
        # Ek aam shabd ("plot") par jawab dena galat hota hai — do match ya
        # category match chahiye, warna query open rehne do.
        if relevance < 20:
            continue
        score = relevance + int(entry.get("priority") or 0)
        if entry.get("source") == "admin_app":
            score += 3  # official inventory/pricing beats informal notes
        if score > 0:
            scored.append((score, entry))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    result = []
    for score, entry in scored[:limit]:
        entry = dict(entry)
        entry["score"] = score
        result.append(entry)
    return result


def best_answer(text: str, query_type: str = "") -> str:
    hits = match(text, query_type, limit=1)
    if not hits:
        return ""
    entry = hits[0]
    answer = (entry.get("answer") or "").strip()
    source = SOURCES.get(entry.get("source") or "manual", "Knowledge base")
    return f"{answer} ({source})"


def list_entries(category: str = "", source: str = "", search: str = "") -> list[dict]:
    sql = "SELECT * FROM kb_entries WHERE active = 1"
    params: list = []
    if category:
        sql += " AND category = ?"
        params.append(category)
    if source:
        sql += " AND source = ?"
        params.append(source)
    if search:
        like = f"%{search}%"
        sql += " AND (question LIKE ? OR answer LIKE ? OR tags LIKE ?)"
        params.extend([like, like, like])
    sql += " ORDER BY category, priority DESC, id DESC"
    return db.q(sql, tuple(params))


def stats() -> dict:
    total = db.q1("SELECT COUNT(*) AS n FROM kb_entries WHERE active = 1") or {"n": 0}
    by_source = db.q(
        "SELECT source, COUNT(*) AS n FROM kb_entries WHERE active = 1 GROUP BY source"
    )
    by_category = db.q(
        "SELECT category, COUNT(*) AS n FROM kb_entries WHERE active = 1 "
        "GROUP BY category ORDER BY n DESC"
    )
    return {"total": total["n"], "by_source": by_source, "by_category": by_category}


def master_summary() -> dict:
    """Merge every source into one brief, flagging conflicts."""
    entries = list_entries()
    groups: dict[str, list[dict]] = {}
    for entry in entries:
        groups.setdefault(entry.get("category") or "general", []).append(entry)

    grouped = []
    for category, items in sorted(groups.items(), key=lambda kv: len(kv[1]), reverse=True):
        grouped.append({
            "category": category,
            "label": query_label(category),
            "count": len(items),
            "items": items[:12],
        })

    conflicts = []
    seen: dict[tuple, set] = {}
    for entry in entries:
        key = ((entry.get("category") or "").lower(),
               re.sub(r"[^a-z0-9]+", "", (entry.get("question") or "").lower())[:40])
        if not key[1]:
            continue
        seen.setdefault(key, set()).add((entry.get("answer") or "").strip())
    for (category, question), answers in seen.items():
        if len(answers) > 1:
            conflicts.append({
                "category": category,
                "label": query_label(category),
                "question": question,
                "answers": sorted(answers)[:4],
            })

    brief_lines = ["RGT GOLA GADDI — MASTER BRIEF", "=" * 34, ""]
    stats_data = stats()
    brief_lines.append(
        f"Knowledge base: {stats_data['total']} entries · "
        + ", ".join(f"{SOURCES.get(s['source'], s['source'])}: {s['n']}" for s in stats_data["by_source"])
    )
    for group in grouped:
        brief_lines.append("")
        brief_lines.append(f"[{group['label']}]")
        for item in group["items"]:
            q = (item.get("question") or "").strip()
            a = (item.get("answer") or "").strip().replace("\n", " ")
            brief_lines.append(f"- {q} → {a} ({SOURCES.get(item.get('source'), item.get('source'))})")
    if conflicts:
        brief_lines.append("")
        brief_lines.append("[CONFLICTS — verify karein]")
        for c in conflicts:
            brief_lines.append(f"- {c['question']}: " + " | ".join(c["answers"]))

    return {
        "grouped": grouped,
        "conflicts": conflicts,
        "stats": stats_data,
        "brief": "\n".join(brief_lines),
    }
