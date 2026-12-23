"""Upload helpers — sab uploads par ek size cap.

Phase 2C-2 (SEC-13): pehle `await file.read()` bina limit ke chalta tha — ek badi file
(ya base64 photo) poora container memory me le leti thi aur service mar jaati thi.
Ab har upload ek hi jagah se guzarta hai aur limit se badi file 413 deti hai.
"""
from __future__ import annotations

from fastapi import HTTPException, UploadFile

MAX_UPLOAD_BYTES = 25 * 1024 * 1024          # 25 MB — recording/audio ke liye bhi kaafi
MAX_DOC_BYTES = 10 * 1024 * 1024             # 10 MB — csv/xlsx/pdf


async def read_upload(file: UploadFile, limit: int = MAX_UPLOAD_BYTES,
                      label: str = "file") -> bytes:
    """File padho, par limit se zyada nahi. Zyada ho to 413."""
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            status_code=413,
            detail=f"{label} bahut badi hai — {limit // (1024 * 1024)} MB tak hi chalti hai",
        )
    return data
