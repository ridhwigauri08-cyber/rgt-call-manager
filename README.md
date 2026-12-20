# RGT Gola Gaddi — Call Manager

Inbound calls (8310433838 → Shubh) ka record, call analysis, knowledge base aur
outbound calling plan — sab ek app me.

- Telephony: **Vobiz** (8310433838) + **Sarvam voice agent** (Shubh ka 08064269488)
- Backend: Python 3.12 + FastAPI
- Database: **Neon.tech Postgres** (free tier) — SQLite sirf local demo ke liye
- Frontend: server-rendered Jinja templates, koi build step nahi
- Deploy: Docker Compose ya systemd + nginx

---

## 1. App kya karta hai

| Kaam | Kaise |
|---|---|
| Inbound call record | Vobiz har call par `/vobiz/answer` hit karta hai. Caller ka number, time, duration, recording, hangup cause — sab save |
| Shubh ko transfer | Answer XML me `<Dial>` Shubh ke number par. Answer na kare to backup number |
| Recording | `<Record recordSession="true">` — poori call (transfer ke baad bhi) MP3 me, URL call record par |
| Analysis | Har call par query type (price, availability, location, documents, payment, booking, complaint), intent score, one-line summary |
| Knowledge base | Admin app / Khatabook / Call app ke CSV-XLSX export seedha import |
| Master summary | Saare sources ek page par, conflicts highlighted, copy-ready brief |
| Outbound plan | Missed calls + repeat callers + high-intent customers ki priority list, har query ka answer KB se, ready call script, ek click me call |
| Outbound call | Vobiz se pehle agent (Shubh) ko call, phir customer bridge |
| Sync (real-time) | Kisan app / Admin app / Khatabook se enquiry, ledger aur catalog webhook par aate hain; jawab turant wapas jaata hai |
| Voice agent (Sarvam) | Shubh ke 08064269488 par aayi call ka transcript + recording + enquiry `/voice/sarvam` par aata hai |

---

## 2. Server par deploy (Ubuntu 22.04/24.04, 15 minute)

### 2.1 Zaroorat
- Ek public server (1 vCPU / 1 GB RAM kaafi hai), static IP
- Ek domain ya subdomain, HTTPS ke saath (Vobiz sirf HTTPS webhook accept karta hai)
- Vobiz account: Auth ID, Auth Token, aur 8310433838 number
- Neon.tech account (free tier) — 0.5 GB storage, 1 project kaafi hai

### 2.1a Neon Postgres (5 minute)
1. neon.tech par project banayein, region **AWS ap-southeast-1** (Mumbai ke paas) chunein.
2. Dashboard → **Connection string** → *Pooled connection* copy karein
   (`...-pooler...neon.tech/neondb?sslmode=require`). Yeh `DATABASE_URL` me daalein.
3. Schema ek baar chala dein:
   ```bash
   psql "$DATABASE_URL" -f app/schema.sql
   ```
   (App khud bhi startup par tables bana leta hai — yeh step optional hai.)
4. Neon free tier me compute idle hone par suspend hota hai; pehli query ~1 second slow ho sakti hai.
   `/api/health` ko cron se har 5 minute hit karna ise warm rakhta hai.

### 2.2 Code upload
```bash
sudo apt update && sudo apt install -y docker.io docker-compose-v2 nginx
sudo mkdir -p /opt/rgt && cd /opt/rgt
# zip upload karke yahan extract karein
unzip rgt-call-manager.zip && cd rgt-call-manager
cp .env.example .env
nano .env
```

`.env` me kam se kam yeh bharein:
```
APP_BASE_URL=https://calls.yourdomain.com
VOBIZ_AUTH_ID=MA_XXXXXXXX
VOBIZ_AUTH_TOKEN=...
AGENT_NUMBERS=91<Shubh ka 10 digit number>
ADMIN_PASSWORD=<strong password>
WEBHOOK_TOKEN=<lamba random string>
```

### 2.3 Start
```bash
docker compose up -d --build
docker compose logs -f          # "Application startup complete" dikhna chahiye
curl -s localhost:8000/api/health
```

### 2.4 HTTPS
```bash
sudo cp deploy/nginx.conf /etc/nginx/sites-available/rgt
sudo sed -i 's/calls.yourdomain.com/REAL_DOMAIN/g' /etc/nginx/sites-available/rgt
sudo ln -s /etc/nginx/sites-available/rgt /etc/nginx/sites-enabled/rgt
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d REAL_DOMAIN
sudo nginx -t && sudo systemctl reload nginx
```

### 2.5 Vobiz console (sabse important step)
1. Vobiz dashboard → **Applications** → naya application banayein.
2. **Answer URL**: `https://REAL_DOMAIN/vobiz/answer?token=<WEBHOOK_TOKEN>`
   Method: **POST**
3. **Hangup URL**: `https://REAL_DOMAIN/vobiz/hangup?token=<WEBHOOK_TOKEN>`
4. Application ko **8310433838** number par assign karein.
5. Number par incoming call ka routing "Application" par set ho — tab hi call hamare app se guzregi.

> `WEBHOOK_TOKEN` set nahi kiya to URL me `?token=` nahi lagega. Token rakhna behtar hai,
> warna koi bhi aapke webhook par fake call bhej sakta hai.

### 2.6 Pehla test
Apne mobile se 8310433838 par call karein. 10 second baad dashboard par call dikhni chahiye
(status `ringing`/`answered`, recording URL thodi der me aayega).

---

## 3. Daily use

### Call records
`/calls` — filter by direction, status, topic, date. Kisi call par click: transcript,
notes, outcome, recording, "Transfer to Shubh" button (live call ke liye).

Notes likhne par app dobara classify karta hai — isliye Shubh ko sirf 1 line likhni hai,
topic khud tag ho jata hai.

### Knowledge base import
`/import` → source chunein → file upload:

| Source | File | Kya banta hai |
|---|---|---|
| RGT Admin App | plots/rate/availability export | KB entries (category price/availability/...) |
| Khatabook | party ledger export | Customers + balance + ledger rows |
| Call Management App | instructions/policy notes | KB entries |

Columns khud pehchane jaate hain: `question/query/topic`, `answer/detail/description`,
`name/party`, `phone/mobile`, `amount/balance`, `category/type`, `tags/keywords`.
Header row zaroori hai. CSV (comma ya semicolon) aur XLSX dono chalte hain.

Import ke baad `/summary` par sab kuch ek jagah, source ke naam ke saath, aur
conflicts (ek hi sawaal ke do alag jawab) highlighted.

### Outbound plan
`/plan` → **Generate plan**:
- Missed / no-answer callers → priority 70+
- Repeat callers, high-intent topics (booking, payment, site visit) → extra priority
- Khatabook me pending balance → +5
- Jinka outcome "Booking done / Not interested / Wrong number" hai → skip

Har item par: query ka jawab (KB se, source ke saath), ready script, **Call now** button.
"Call now" par Vobiz pehle Shubh ko ring karta hai, Shubh uthate hi customer bridge ho jata hai
(caller ID = 8310433838), aur call record + recording automatically ban jaati hai.

Status: pending → calling → called → answered / converted / not_interested / unreachable.
CSV export: `/plan/export.csv`.

---

## 3A. Sync — Kisan app, Admin app, Khatabook (real-time)

Call manager hub hai. Teen endpoints, sab JSON POST:

### Naya enquiry (Kisan app dashboard form / Admin app)
`POST /sync/enquiry`
```json
{
  "source": "kisan_app",
  "external_id": "KIS-1042",
  "phone": "9876543210",
  "name": "Ramesh Verma",
  "product": "40x60 plot",
  "query": "rate kitna hai aur registry kab hogi"
}
```
Jawab turant milta hai:
```json
{"status": "answered", "enquiry_id": 12, "query_type": "price",
 "answer": "40x60 plot ka rate ₹1,850 per sqft hai…", "answer_source": "admin_app"}
```
`status: "open"` matlab kisi app me jawab nahi mila — wo Enquiries page par open query ban jaati hai.

Aapke Kisan/Admin lambda ka query object seedha chalta hai (mapping built-in):
```json
{"source": "admin_app", "queryId": "3f1a-...", "mobile": "98220...",
 "callerName": "Rakesh", "question": "registry kab hogi", "intent": "DOCUMENT",
 "needsFollowUp": true, "callId": "sarvam-abc"}
```
`intent` (RATE/SELL/PAYMENT/DOCUMENT/BOOKING/VISIT) apne aap query type me map ho jata hai.

### Khatabook rows
`POST /sync/ledger` — teeno shape chalti hain:
- `{"rows": [{"name": "...", "phone": "...", "balance": "7500"}]}`
- seedha list `[{"name": ...}]`
- aapka bridge shape: `{"entity": "account", "data": {"name": "...", "mobile": "...", "balance": "15250.50"}}`

### Sarvam voice agent (Shubh ka direct number)
`POST /voice/sarvam?key=<VOICE_WEBHOOK_SECRET>`
```json
{"app_id": "...", "interaction_id": "int-9f8e7d", "user_phone_number": "+919733334444",
 "duration": 142,
 "interaction_transcript": [{"role": "user", "indic_text": "plot ka rate kitna hai"}],
 "final_agent_variables": {"query_id": "Q-778", "query": "...", "intent": "RATE"},
 "recording_url": "https://.../rec-9f8e7d.mp3"}
```
App `interaction_id` se call record banata hai (duplicate safe), transcript se topic classify karta hai,
recording URL jodta hai, aur `query_id` ho to enquiry bhi bana deta hai.

### Admin app catalog
`POST /sync/catalog` — `{"rows": [{"product": "50x80 corner", "rate": "2100", "availability": "2 plots"}]}`

### Auth (teeno tarike chalte hain)
1. `X-RGT-Signature: <HMAC-SHA256(body, SYNC_SECRET)>`
2. `?token=<SYNC_SECRET>` ya `?key=<...>` (Sarvam style)
3. `X-Khatabook-Key: <KHATABOOK_KEY>` — Khatabook bridge ka apna header (KHATABOOK_KEY2 bhi)
   `X-Api-Key` aur `X-Sync-Token` bhi accept hote hain.

Purana tarika (sirf shared secret):
- header `X-RGT-Signature: <HMAC-SHA256(body, secret)>`, ya
- query `?token=<SYNC_SECRET>`

### Idempotency
Har event `(source, kind, external_id)` par unique hai — dobara bhejne par `{"status": "duplicate"}` aata hai, double entry nahi banti.

### Wapas push (outbox)
Jab jawab ban jaata hai, app `POST {connector}/sync/event` par bhejta hai:
```json
{"event": "query_answered", "from": "call_manager",
 "payload": {"phone": "...", "query": "...", "answer": "...", "answered_by": "shubh"}}
```
Connector URLs `Settings → Sync` me daalein. App down ho to event outbox me reh jaata hai;
`POST /sync/flush` (ya Enquiries page ka "Push to apps") se retry hota hai — 9 attempts ke baad `failed`.
Cron: `*/5 * * * * curl -X POST https://DOMAIN/sync/flush` (login cookie ke saath, ya apne scheduler se).

### Answer kahan se aata hai (order)
1. **Khatabook** — payment/balance wali query par seedha balance.
2. **Admin app / KB** — rate, availability, registry, booking, location.
3. Kuch na mile to **open query** — Shubh Enquiries page par admin ki help se jawab likhta hai;
   wo jawab **KB entry ban jaata hai** (agli baar auto-answer) aur usi answer ke saath **outbound call** queue me chala jaata hai.

### Caller ID rule
| Enquiry kahan se aayi | Callback kaise |
|---|---|
| 8310433838 par forward hoke | Vobiz se, caller ID **8310433838**, Shubh bolta hai |
| Shubh ke number par direct | Shubh apne phone se (`tel:` link) — Vobiz sirf apne owned number ko caller ID banata hai |
| Kisan app form | Vobiz se, caller ID 8310433838 |
| Shubh ke 08064269488 par direct (Sarvam agent) | Call record Sarvam webhook se; callback Shubh khud karta hai |

---

## 4. Recording aur consent (zaroori)

Call recording India me DPDP Act aur telecom rules ke under caller ki jaankari/consent
maangti hai. App greeting me "call quality ke liye record ho rahi hai" jodne ki salah deta hai —
`Settings → Greeting` me yeh line add kar dein, jaise:

> "Yeh call quality aur training ke liye record ho rahi hai."

Aur `RECORD_CALLS=false` karke recording band bhi kar sakte hain.

---

## 5. Settings page
- Shubh ka number (comma se multiple), backup number
- Greeting text (jo caller sunta hai)
- Outbound mode: agent-first (default) ya customer-first
- Vobiz webhook URLs (copy karke console me paste karein)
- Health: `/api/health`

---

## 6. Developer notes

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATA_DIR=./data
uvicorn app.main:app --reload
python -m app.seed          # demo data (dashboard dikhane ke liye)
pytest -q                   # 27 tests (embedded Postgres par chalte hain)
```

| File | Kaam |
|---|---|
| `app/main.py` | routes: webhooks + dashboard |
| `app/vobiz.py` | Vobiz REST client + XML builders |
| `app/analytics.py` | classification, summary, insights |
| `app/kb.py` | import, search, master summary |
| `app/outbound.py` | plan generation, script, click-to-call |
| `app/db.py` | SQLite layer, settings |
| `app/auth.py` | password hash + signed cookie |
| `app/sync.py` | kisan/admin/khatabook sync, Sarvam call ingest, answer engine, outbox |

Database Neon par hai — backup Neon ke **Restore / Branch** se hota hai (dashboard me one-click).
Rozana `pg_dump "$DATABASE_URL" > backup.sql` cron se lena behtar hai (free tier me 0.5 GB limit).

### Vobiz endpoints jo use hote hain
- `POST /api/v1/Account/{auth_id}/Call/` — outbound call
- `POST /api/v1/Account/{auth_id}/Call/{call_uuid}/` — transfer (legs: aleg)
- XML: `<Speak>`, `<Record>`, `<Dial>`, `<Hangup>`

### Troubleshooting
| Problem | Karan / fix |
|---|---|
| Call aati hai par dashboard khaali | Vobiz application me Answer URL galat ya server HTTPS par nahi. `curl https://DOMAIN/api/health` check karein |
| Call cut ho jati hai | Answer URL 200 + valid XML nahi de raha; `docker compose logs -f` dekhein |
| Shubh tak call nahi pahunchti | `Settings` me agent number E.164 format me (91XXXXXXXXXX) |
| Recording nahi aayi | `RECORD_CALLS=true` hai? Vobiz recording callback URL public HTTPS hona chahiye |
| "Vobiz credentials missing" | `.env` me Auth ID/Token, phir `docker compose up -d` |
| Outbound call fail | Caller ID (8310433838) Vobiz account me verified/owned hona chahiye |

---

## 7. Build
`v2.1.0` — 20 Dec 2026 (Neon Postgres + Sarvam + Khatabook header auth). Build stamp har page ke footer me dikhta hai.
