"""
Neon support function ka client — Kisan/Admin Lambda se.

Env (Lambda → Configuration → Environment):
  SUPPORT_FN_URL    https://<branch>-answer-support-questions.<region>.neon.tech
  SUPPORT_FN_KEY    (optional) shared key — Neon function me check add karna ho to
  SUPPORT_FN_TIMEOUT  default 2.5 second (call ke beech me wait nahi karana)

Design: fail-safe. Neon down/slow ho to `None` lautata hai, caller apna local
jawab (DynamoDB) use karta hai — support chat kabhi block nahi hota.
"""
import json
import os
import time
import urllib.error
import urllib.request


def _url():
    return str(os.environ.get('SUPPORT_FN_URL') or '').rstrip('/')


def _key():
    return str(os.environ.get('SUPPORT_FN_KEY') or '')


def _timeout():
    try:
        return float(os.environ.get('SUPPORT_FN_TIMEOUT') or 6.0)
    except ValueError:
        return 2.5


def ask(question, phone='', top=3):
    """Neon function se jawab. Jawab na mile ya fail ho to None."""
    base = _url()
    question = str(question or '').strip()
    if not base or not question:
        return None

    payload = json.dumps({
        'question': question[:600],
        'phone': str(phone or ''),
        'top': top,
    }).encode('utf-8')

    request = urllib.request.Request(base, data=payload, method='POST')
    request.add_header('Content-Type', 'application/json')
    key = _key()
    if key:
        request.add_header('Authorization', 'Bearer ' + key)

    data = None
    last_error = None
    for attempt in range(2):   # Neon cold start ke liye ek retry
        try:
            with urllib.request.urlopen(request, timeout=_timeout()) as response:
                data = json.loads(response.read().decode('utf-8'))
            break
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                time.sleep(1.5)
    if data is None:
        print('support_fn ask fail:', repr(last_error))
        return None

    if not isinstance(data, dict) or not data.get('answered'):
        return None

    return {
        'answer': str(data.get('answer') or ''),
        'source': str(data.get('source') or ''),
        'category': str(data.get('category') or ''),
        'score': data.get('score') or 0,
        'enquiry_id': data.get('enquiry_id'),
    }


def health():
    """Deploy check — function zinda hai ya nahi."""
    base = _url()
    if not base:
        return {'configured': False}
    try:
        with urllib.request.urlopen(base, timeout=_timeout()) as response:
            return {'configured': True, 'ok': True, 'body': json.loads(response.read().decode())}
    except Exception as exc:
        return {'configured': True, 'ok': False, 'error': repr(exc)[:200]}
