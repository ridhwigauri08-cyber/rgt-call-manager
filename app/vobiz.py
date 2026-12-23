"""Vobiz API client and VobizXML builders.

Inbound: 8310433838 -> our answer URL -> <Speak> + <Record> + <Dial> to Shubh.
Outbound: REST call to the agent first, then <Dial> the customer.

Docs: https://www.vobiz.ai/docs  (auth headers X-Auth-ID / X-Auth-Token)
"""
from __future__ import annotations

import time
from urllib.parse import urlencode
from xml.sax.saxutils import escape

import httpx

from .config import settings


class VobizError(RuntimeError):
    """Raised when Vobiz rejects a request or is unreachable."""

    def __init__(self, message: str, status: int | None = None, body: str = ""):
        super().__init__(message)
        self.status = status
        self.body = body


def _headers() -> dict:
    if not settings.vobiz_configured:
        raise VobizError(
            "Vobiz credentials missing: set VOBIZ_AUTH_ID and VOBIZ_AUTH_TOKEN in .env",
            status=None,
        )
    return {
        "X-Auth-ID": settings.vobiz_auth_id,
        "X-Auth-Token": settings.vobiz_auth_token,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _url(path: str) -> str:
    return f"{settings.vobiz_api_base}/Account/{settings.vobiz_auth_id}/{path.lstrip('/')}"


def _post(path: str, payload: dict) -> dict:
    # Phase 2C (BUG-13): ek transient 502/timeout se click-to-call fail ho jaata tha aur item
    # 30 minute tak 'calling' pada rehta tha. Ab 3 koshish, thoda badhta wait (0.5s, 1.5s).
    last_exc = None
    resp = None
    for attempt in range(3):
        try:
            with httpx.Client(timeout=settings.vobiz_timeout) as client:
                resp = client.post(_url(path), json=payload, headers=_headers())
        except httpx.HTTPError as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(0.5 * (attempt + 1))
                continue
            raise VobizError(f"Vobiz unreachable: {exc}") from exc
        if resp.status_code >= 500 and attempt < 2:
            time.sleep(0.5 * (attempt + 1))
            continue
        break
    if resp is None:
        raise VobizError(f"Vobiz unreachable: {last_exc}")
    if resp.status_code >= 400:
        raise VobizError(
            f"Vobiz {resp.status_code}: {resp.text[:400]}",
            status=resp.status_code,
            body=resp.text,
        )
    try:
        return resp.json()
    except ValueError:
        return {"raw": resp.text}


def make_call(
    to: str,
    answer_url: str,
    hangup_url: str = "",
    ring_timeout: int = 45,
    time_limit: int = 3600,
    caller_name: str = "",
) -> dict:
    """Place an outbound call. Returns {api_id, request_uuid, message}."""
    payload = {
        "from": settings.outbound_caller_id,
        "to": to,
        "answer_url": answer_url,
        "answer_method": "POST",
        "ring_timeout": ring_timeout,
        "time_limit": time_limit,
    }
    if hangup_url:
        payload["hangup_url"] = hangup_url
        payload["hangup_method"] = "POST"
    if caller_name:
        payload["caller_name"] = caller_name[:50]
    return _post("Call/", payload)


def transfer_call(call_uuid: str, aleg_url: str = "", bleg_url: str = "",
                  legs: str = "aleg") -> dict:
    payload: dict = {"legs": legs}
    if aleg_url:
        payload["aleg_url"] = aleg_url
        payload["aleg_method"] = "POST"
    if bleg_url:
        payload["bleg_url"] = bleg_url
        payload["bleg_method"] = "POST"
    return _post(f"Call/{call_uuid}/", payload)


def hangup_call(call_uuid: str) -> dict:
    return _post(f"Call/{call_uuid}/", {"legs": "both"})


def start_recording(call_uuid: str, callback_url: str, transcription_url: str = "",
                    time_limit: int = 3600, stereo: bool = True) -> dict:
    payload = {
        "time_limit": time_limit,
        "file_format": "mp3",
        "record_channel_type": "stereo" if stereo else "mono",
        "callback_url": callback_url,
        "callback_method": "POST",
    }
    if transcription_url:
        payload["transcription_type"] = "auto"
        payload["transcription_url"] = transcription_url
    return _post(f"Call/{call_uuid}/Record/", payload)


# --------------------------------------------------------------------------
# VobizXML builders
# --------------------------------------------------------------------------

def xml_response(body: str) -> str:
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<Response>{body}</Response>'


def speak(text: str, language: str = "hi-IN", voice: str = "female") -> str:
    return (f'<Speak language="{language}" voice="{voice}">'
            f'{escape(text or "")}</Speak>')


def record_session(callback_url: str, max_length: int = 3600) -> str:
    return (f'<Record recordSession="true" fileFormat="mp3" maxLength="{max_length}" '
            f'redirect="false" callbackUrl="{escape(callback_url)}" '
            f'callbackMethod="POST"/>')


def dial(numbers: list[str], caller_id: str, action_url: str, callback_url: str,
         timeout: int = 35, time_limit: int = 3600) -> str:
    """Dial one or more numbers; the first to answer is bridged."""
    inner = "".join(f"<Number>{escape(n)}</Number>" for n in numbers if n)
    return (
        f'<Dial callerId="{escape(caller_id)}" timeout="{timeout}" '
        f'timeLimit="{time_limit}" action="{escape(action_url)}" method="POST" '
        f'callbackUrl="{escape(callback_url)}" callbackMethod="POST">'
        f'{inner}</Dial>'
    )


def hangup() -> str:
    return "<Hangup/>"


def webhook_url(path: str, **params) -> str:
    """Absolute callback URL, with the shared webhook token when configured."""
    base = settings.base_url.rstrip("/") + path
    query = {k: v for k, v in params.items() if v not in (None, "")}
    if settings.webhook_token:
        query["token"] = settings.webhook_token
    return f"{base}?{urlencode(query)}" if query else base
