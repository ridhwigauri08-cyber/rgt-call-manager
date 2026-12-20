# Kisan app ↔ Neon support function — linking guide

Kisan app ka backend **AWS Lambda (DynamoDB)** par hai. Naya answer engine **Neon**
par hai. Dono ko jodne ka tareeka wahi hai jo aap Khatabook ke saath use kar rahe hain:
**Lambda se HTTPS call**.

```
Kisan app (mobile)
      │  POST /public/support-answer  {question, mobile}
      ▼
API Gateway → Lambda (RGT-Lambda-clean)
      │
      ├─ 1. Neon function  POST https://<fn-url>/   (2.5s timeout)
      │        └─ Neon Postgres: kb_entries se jawab
      │
      ├─ 2. Neon fail/timeout → Lambda local (DynamoDB `queries`, answered)
      │
      └─ 3. Kuch na mile → {answered: false} → app /voice/query se query darj kare
```

Lambda ko Neon ka **sirf ek URL** pata hona chahiye — Neon ka DB password Lambda me
nahi jaata. Isi wajah se yeh "pull-only" sync se aage jaakar ek chhota RPC ban jaata hai.

## 1. Files copy karein

| File | Kahan |
|---|---|
| `app/support_fn.py` | `<lambda-repo>/app/support_fn.py` (naya) |
| `app/routes_support.py` | `<lambda-repo>/app/routes_support.py` (naya) |

## 2. Route jodein (`lambda_function.py`)

Import me:

```python
from app import (routes_core, routes_farmers, routes_jobs, routes_leads,
                 routes_kisaani, routes_public, routes_receipts, routes_stock, routes_accounts, routes_khatabook,
                 routes_sync, routes_support,
                 routes_users, routes_voice, routes_voice_tools,
                 routes_weather, routes_upload, bootstrap)
```

ROUTES list me:

```python
    # ---- support chat (Neon function backup engine)
    ('POST', '/public/support-answer', 'public', None, routes_support.answer),
    ('GET',  '/internal/support-health', 'voice', None, routes_support.health),
```

## 3. Environment variables (Lambda)

| Name | Value |
|---|---|
| `SUPPORT_FN_URL` | Neon function ka URL (`https://<branch>-answer-support-questions.<region>.neon.tech`) |
| `SUPPORT_FN_KEY` | optional shared key |
| `SUPPORT_FN_TIMEOUT` | `2.5` (default) |

## 4. Deploy ke baad test

```bash
# Neon function zinda hai?
curl https://<lambda-url>/internal/support-health?key=<VOICE_API_KEY>

# jawab aata hai?
curl -X POST https://<lambda-url>/public/support-answer \
  -H 'Content-Type: application/json' \
  -d '{"question":"40x60 ka rate kya hai","mobile":"9812345678"}'
```

Response:

```json
{"answered": true, "engine": "neon_function",
 "answer": "40x60 plot ka rate ₹1,850 per sqft hai...", "source": "admin_app"}
```

`engine` batata hai kisne jawab diya — `neon_function`, `lambda_local`, ya `none`.

## 5. App side (Flutter / native)

- Support chat ka send button `POST {lambda}/public/support-answer` call kare
- `answered: true` → jawab bubble me dikhayein
- `answered: false` → "Team ko bhej diya" dikhayein aur `/voice/query` se query darj karein
- `engine: lambda_local` aaye to bhi user ko kuch farak nahi padta (silent fallback)

## 6. Kyun yeh design

| Fayda | Detail |
|---|---|
| Lambda me Neon ka password nahi | sirf URL + optional key |
| Support chat kabhi block nahi | 2.5s timeout + DynamoDB fallback |
| Neon down ho to app chalta rahe | engine `lambda_local` |
| Naya KB content | Neon me add karte hi agli call se live |
| Cost | Neon function sirf call par chalta hai |

## 7. Deploy check (Neon side)

```bash
neon functions list
neon functions logs answer-support-questions
```

Agar function list me nahi hai: `neon link` ke baad
`neon functions deploy answer-support-questions --src neon-functions/answer-support-questions/index.ts`
dobara chalayein, aur `neon.ts` ka `src` path check karein.
