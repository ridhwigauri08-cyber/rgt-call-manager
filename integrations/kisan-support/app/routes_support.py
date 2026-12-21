"""
Support answer route — Kisan/Admin app ke support chat ke liye.

Flow:
  1. Neon function (answer-support-questions) — primary answer engine
  2. Lambda local (DynamoDB `queries` ki purani answered queries) — backup
  3. Kuch na mile -> answered: False, taaki app query darj kar sake

Route (lambda_function.py me jodein):
  ('POST', '/public/support-answer', 'public', None, routes_support.answer),
  ('GET',  '/internal/support-health', 'voice', None, routes_support.health),
"""
import re

from . import db, support_fn
from .core import HttpError, ok

STOPWORDS = {
    'hai', 'ka', 'ki', 'ke', 'ko', 'me', 'mein', 'se', 'par', 'aur', 'the',
    'a', 'an', 'of', 'for', 'is', 'to', 'kya', 'hota', 'hoti', 'kitna', 'kitne',
}


def _tokens(text):
    words = re.findall(r'[a-z0-9\u0900-\u097F]+', str(text or '').lower())
    return {w for w in words if len(w) > 2 and w not in STOPWORDS}


def _local_answer(question):
    """DynamoDB me purani answered queries se sabse milta-julta jawab."""
    wanted = _tokens(question)
    if not wanted:
        return None
    try:
        rows = db.scan('queries', limit=300) or []
    except Exception as exc:
        print('local scan fail:', repr(exc))
        return None

    best = None
    best_score = 0
    for row in rows:
        answer = str(row.get('answerGiven') or '').strip()
        if not answer:
            continue
        hay = _tokens(' '.join([
            str(row.get('question') or ''),
            str(row.get('summary') or ''),
            str(row.get('subjectLabel') or ''),
            answer,
        ]))
        score = len(wanted & hay) * 10
        if score > best_score:
            best_score = score
            best = {
                'answer': answer,
                'source': 'lambda_queries',
                'category': str(row.get('intent') or ''),
                'score': score,
                'queryId': row.get('queryId'),
            }

    return best if best_score >= 20 else None


def answer(ctx):
    """POST /public/support-answer  {question, mobile?}"""
    body = ctx.get('body') or {}
    question = str(body.get('question') or body.get('query') or '').strip()
    phone = str(body.get('mobile') or body.get('phone') or '').strip()
    if not question:
        raise HttpError(400, 'question zaroori hai')

    remote = support_fn.ask(question, phone)
    if remote:
        return ok({
            'answered': True,
            'engine': 'neon_function',
            'question': question,
            **remote,
        })

    local = _local_answer(question)
    if local:
        return ok({
            'answered': True,
            'engine': 'lambda_local',
            'question': question,
            **local,
        })

    return ok({
        'answered': False,
        'engine': 'none',
        'question': question,
        'note': 'Jawab nahi mila — app query darj kar sakti hai (/voice/query)',
        'support_error': support_fn.last_error() or '',
    })


def health(ctx):
    """GET /internal/support-health — Neon function reachable hai ya nahi."""
    return ok(support_fn.health())
