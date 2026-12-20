# Deploy guide — RGT Gola Gaddi Call Manager

Repo me do cheezein hain:

```
app/          FastAPI backend (Neon Postgres)
mobile/       Flutter app (Shubh ke phone ke liye)
deploy/       nginx config
tests/        28 tests (embedded Postgres par chalte hain)
```

Teen jagah deploy hota hai: **Neon (database)**, **app host (backend)**, **AWS Lambda (patch)**.

---

## 1. Neon console — database (free tier)

1. [console.neon.tech](https://console.neon.tech) → **New Project**
   - Name: `rgt-call-manager`
   - Region: **AWS ap-southeast-1** (Singapore — Mumbai ke paas)
   - Postgres version: default (16/17)
2. Dashboard → **Connect** → connection string copy karein. **Pooled connection** chunein
   (host me `-pooler` dikhega):
   ```
   postgresql://user:pass@ep-xxxx-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require
   ```
3. Schema banayein — do tareeke:
   - **SQL Editor** me `app/schema.sql` ka poora content paste karke Run, ya
   - terminal se: `psql "$DATABASE_URL" -f app/schema.sql`
4. Free tier: 0.5 GB storage, 1 project, compute idle par suspend. `/api/health` ko
   har 5 min hit karne se warm rehta hai (cron: `curl -s https://DOMAIN/api/health`).

> **Neon "function" ke baare me:** aapka Khatabook `neon/handlers.ts` (Deno-style function) use
> karta hai. Yeh backend **Python/FastAPI** hai, isliye Neon sirf **database** deta hai —
> app ko kisi host par chalana hoga (step 2). Agar aap ise bhi Neon function banana chahein to
> alag port karna padega (pooch lein, kar dunga).

---

## 2. Backend deploy — Render (free, sabse aasan)

1. [render.com](https://render.com) → **New → Web Service** → **Build from a Git repository**
   → `ridhwigauri08-cyber/rgt-call-manager` chunein.
2. Settings:
   | Field | Value |
   |---|---|
   | Runtime | **Docker** (repo me `Dockerfile` hai) |
   | Region | Singapore |
   | Instance | Free |
   | Health check path | `/api/health` |
3. **Environment** me yeh daalein (values apne paas rakhein, repo me kabhi na commit karein):

   | Name | Kahan se |
   |---|---|
   | `DATABASE_URL` | Neon pooled connection string |
   | `APP_BASE_URL` | `https://rgt-call-manager.onrender.com` (deploy ke baad jo URL mile) |
   | `ADMIN_USER` / `ADMIN_PASSWORD` | apna login |
   | `SESSION_SECRET` | lamba random string |
   | `WEBHOOK_TOKEN` | Vobiz webhook ke liye |
   | `SYNC_SECRET` | teeno app ka shared secret |
   | `VOICE_WEBHOOK_SECRET` | Sarvam webhook ka secret |
   | `KHATABOOK_KEY`, `KHATABOOK_KEY2` | Khatabook bridge keys |
   | `MAIN_ENQUIRY_NUMBER` | `8310433838` |
   | `AGENT_NAME` | `Shubh` |
   | `AGENT_NUMBERS` | Shubh ka mobile (91XXXXXXXXXX) |
   | `AGENT_DIRECT_NUMBER` | `08064269488` |
   | `OUTBOUND_CALLER_ID` | `8310433838` |
   | `VOBIZ_AUTH_ID`, `VOBIZ_AUTH_TOKEN` | Vobiz dashboard |
   | `COOKIE_SECURE` | `true` |
4. Deploy → `https://<app>.onrender.com/api/health` par `{"status":"ok"}` aana chahiye.

**Free tier ka catch:** Render free instance 15 min idle ke baad sota hai (pehla request ~50s).
Webhook ke liye better: ek chhota VPS (₹350/mo) ya Fly.io. Dono par wahi `Dockerfile` chalta hai:
```bash
docker compose up -d --build     # repo root me
```

---

## 3. Vobiz + Sarvam webhook (backend deploy ke baad)

| Kahan | URL |
|---|---|
| Vobiz application → Answer URL | `https://DOMAIN/vobiz/answer?token=<WEBHOOK_TOKEN>` |
| Vobiz → Hangup URL | `https://DOMAIN/vobiz/hangup?token=<WEBHOOK_TOKEN>` |
| Sarvam voice agent → webhook | `https://DOMAIN/voice/sarvam?key=<VOICE_WEBHOOK_SECRET>` |
| Kisan/Admin lambda → call manager | `https://DOMAIN/sync/enquiry?token=<SYNC_SECRET>` |
| Khatabook bridge → call manager | `https://DOMAIN/sync/ledger` (header `x-khatabook-key`) |

---

## 4. `rgt-sync-patch.zip` kahan upload karna hai

Yeh **call manager repo me nahi** jaata. Yeh **aapke Lambda backend** (`RGT-Lambda-clean`)
ka patch hai. Teen files, teen jagah:

| Patch file | Kahan jaati hai |
|---|---|
| `app/routes_sync.py` | `<lambda-repo>/app/routes_sync.py` (**naya file**) |
| `lambda_function.py` | `<lambda-repo>/lambda_function.py` (replace — 2 routes + import jude hain) |
| `app/routes_khatabook.py` | `<lambda-repo>/app/routes_khatabook.py` (replace — `push_to_call_manager()` juda) |

Steps:
```bash
# 1. apne lambda repo me
cd RGT-Lambda-clean
cp <patch>/app/routes_sync.py      app/
cp <patch>/lambda_function.py      .
cp <patch>/app/routes_khatabook.py app/

# 2. deploy (jo bhi aap use karte hain)
zip -r function.zip lambda_function.py app/          # Lambda console → Upload from .zip
# ya: sam deploy / serverless deploy / CI pipeline

# 3. Lambda → Configuration → Environment
CALL_MANAGER_URL=https://DOMAIN
CALL_MANAGER_TOKEN=<SYNC_SECRET ki hi value>

# 4. check
curl https://<lambda-url>/sync/health
# {"ok": true, "callManagerUrl": true, "tokenSet": true}
```

**Zaroori:** `app/__init__.py` ko chhedna nahi hai (patch me nahi hai). Baaki `app/` files
jaisi hain waisi rakhein.

Khatabook side par kuch badalna nahi — bridge ab `x-khatabook-key` header ke saath hi kaam karta
hai (app wahi accept karta hai), aur naya `push_to_call_manager()` `?token=` param bhejta hai.

---

## 5. Flutter app (mobile/)

```bash
cd mobile
flutter pub get
flutter analyze                     # pehli baar yahan se shuru karein
flutter run --dart-define=API_BASE=https://DOMAIN
flutter build apk --release         # Shubh ke phone ke liye APK
```

Server URL login screen par bhi daal sakte hain (save ho jata hai). Build ke baad APK
`mobile/build/app/outputs/flutter-apk/app-release.apk` me milti hai.

---

## 6. Pehla din — checklist

1. `curl https://DOMAIN/api/health` → `{"status":"ok"}`
2. Dashboard login → `/settings` me Shubh ka number, greeting, connectors bharein
3. 8310433838 par test call → `/calls` me record + recording URL
4. Kisan app se ek enquiry → `/enquiries` me dikhe (auto answer ya open)
5. Khatabook me ek account update → `/api/calls` ke customer me balance
6. Shubh ke 08064269488 par ek call → Sarvam webhook se `/calls` me
7. `/plan` → **Generate plan** → ek call "Call now" se test karein

---

## 7. Backup aur monitoring

```bash
# rozana backup (cron)
pg_dump "$DATABASE_URL" > backup-$(date +%F).sql
```
Neon dashboard → **Branches** se point-in-time restore bhi milta hai (free tier me 6 ghante).

Logs: Render/Fly dashboard, ya `docker compose logs -f`.
