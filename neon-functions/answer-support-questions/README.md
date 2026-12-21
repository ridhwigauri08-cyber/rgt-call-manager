# Neon Function — `answer-support-questions`

> **Slug:** deploy ke waqt slug `supportanswers` rakhein.
> Neon rule: 1-20 lowercase letters + digits, **hyphen nahi** — isliye
> `answer-support-questions` slug invalid hai (folder ka naam alag hai).

KB (`kb_entries`) se support sawaalon ka jawab deta hai. Jawab na mile to
`enquiries` me **open query** darj kar deta hai (team follow-up ke liye).

## Request / response

```bash
curl -X POST https://<function-url>/ \
  -H 'Content-Type: application/json' \
  -d '{"question":"40x60 ka rate kya hai","phone":"9812345678"}'
```

```json
{
  "answered": true,
  "answer": "40x60 plot ka rate ₹1,850 per sqft hai...",
  "source": "admin_app",
  "category": "price",
  "score": 40,
  "alternatives": [],
  "enquiry_id": null
}
```

Jawab na mile to:

```json
{"answered": false, "answer": "", "enquiry_id": 42,
 "note": "KB me jawab nahi mila — open query darj kar di"}
```

`GET /` health deta hai (KB kitni entries hain, DB juda hai ya nahi).

## Deploy (Neon CLI)

```bash
npm install -g neon@latest      # ya: npx neon@latest
neon link                        # project + branch select

# ek function deploy
neon functions deploy answer-support-questions \
  --src neon-functions/answer-support-questions/index.ts

# ya poora config
neon deploy
```

Env: Neon apne aap `DATABASE_URL` deta hai (branch ke hisaab se).
Agar function ko alag DB chahiye to `--env DATABASE_URL=...` de sakte hain.

Deploy ke baad URL milega: `https://<branch>-answer-support-questions.<region>.neon.tech`

## Kaam kaise karta hai

1. `kb_entries` (active) me se tokens match karta hai — kam se kam 2 shabd match chahiye
   (warna aam shabd "plot" par galat jawab chala jata hai)
2. Score = match × 10 + entry priority; `admin_app` entries ko priority se upar rakha hai
3. Kuch na mile to `enquiries` me `status='open'` row ban jati hai
4. Response me `source` batata hai jawab kahan se aaya (`admin_app`, `manual`, `call_app`)

## Isko kahan use karein

- **Sarvam voice agent** ke HTTP tool ke roop me (MCP se halka raasta)
- **Kisan / Admin app** me "support" chat ke liye
- **Call manager** ke `/sync/enquiry` ka backup jawab engine

## Deploy fail ho to (troubleshooting)

| Error | Wajah | Fix |
|---|---|---|
| `Cannot find module '@neon/functions'` | Neon helper package resolve nahi hua | **fix ho gaya** — function ab sirf `pg` use karta hai |
| `Cannot find module 'pg'` | function folder me install nahi | `cd neon-functions/answer-support-questions && npm install` |
| `Function not found` / purana function gayab | `neon.ts` replace ho gaya tha | purane `neon.ts` me sirf naya entry **add** karein (replace na karein) |
| `DATABASE_URL is not set` | env bind nahi hua | `--env DATABASE_URL=$DATABASE_URL` ya Neon branch env use karein |
| `SyntaxError` / bundle fail | TS target purana | `--src` wala single-file deploy use karein |

Deploy ke baad turant test:

```bash
curl -s https://<function-url>/ | head -c 200
# {"ok":true,"function":"answer-support-questions","kb_entries":N,"database":true}
```

## Sync function ka deploy bhi fail ho raha ho

Aapka purana `functions/lambda-sync.ts` `@neon/functions` import karta hai. Wo package
resolve na ho to deploy fail hota hai. Do options:

1. **Simple** — `import { attachDatabasePool } from "@neon/functions";` line aur
   `attachDatabasePool(pool);` call hata dein. `pg` ka pool bina uske bhi chalta hai.
2. `neon.ts` me dono functions ek saath rakhein (neeche example), warna ek deploy
   dusre ko overwrite kar deta hai.
