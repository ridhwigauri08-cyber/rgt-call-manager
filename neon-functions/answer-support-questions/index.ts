/**
 * Neon Function — answer-support-questions
 *
 * KB (kb_entries) se sabse sahi jawab dhoondhta hai. Jawab na mile to enquiry
 * (open query) darj kar deta hai, taaki team follow-up kar sake.
 *
 * POST /
 *   { "question": "40x60 ka rate kya hai", "phone": "9812345678", "top": 3 }
 *
 * 200 -> {
 *   "answered": true,
 *   "answer": "40x60 plot ka rate ...",
 *   "source": "admin_app",
 *   "category": "price",
 *   "score": 40,
 *   "alternatives": [ ... ],
 *   "enquiry_id": null
 * }
 */

import { Pool } from "pg";

// Sirf `pg` — koi @neon/* package nahi, taaki deploy me resolve fail na ho.
const pool = new Pool({
  connectionString: process.env.DATABASE_URL,
  max: 3,
  idleTimeoutMillis: 10_000,
  connectionTimeoutMillis: 5_000,
});

const STOPWORDS = new Set([
  "hai", "ka", "ki", "ke", "ko", "me", "mein", "se", "par", "aur", "the",
  "a", "an", "of", "for", "is", "to", "kya", "hota", "hoti", "kitna", "kitne",
  "kar", "karna", "karo", "bata", "batao", "bataye", "mujhe", "mera", "meri",
  "ho", "hoga", "hogi", "kab", "kahan", "kaise", "please", "sir", "ji",
  "है", "का", "की", "के", "को", "में", "से", "पर", "और", "क्या", "कर",
]);

// sawaal ka mudda — category boost ke liye
const INTENTS: Record<string, string[]> = {
  price: ["rate", "bhav", "daam", "kimat", "price", "भाव", "दाम", "कीमत", "रेट"],
  payment: ["payment", "paisa", "bhugtan", "kist", "emi", "भुगतान", "पैसा", "किस्त"],
  documents: ["registry", "document", "kagaz", "naksha", "रजिस्ट्री", "कागज", "दस्तावेज"],
  availability: ["available", "possession", "plot", "उपलब्ध", "प्लॉट", "कब मिलेगा"],
  location: ["kahan", "address", "timing", "pata", "कहाँ", "पता", "समय", "टाइमिंग"],
  receipt: ["rasid", "token", "receipt", "रसीद", "टोकन"],
  account: ["account", "khata", "balance", "खाता", "बकाया"],
};

// yeh entries tool ke liye prompt hain, customer ke jawab nahi — inhe skip karo
const META_QUESTIONS = [
  "rate kaise pata chalega",
  "kaunsi faslon ka rate hai",
  "rate kis hisaab se lagta hai",
];

// crop ke naam (Hinglish + Devanagari) -> Lambda ka crop value
const CROPS: Record<string, string[]> = {
  gehun: ["gehu", "gehun", "gehun", "गेहूं", "गेहू", "wheat"],
  dhan: ["dhan", "dhaan", "धान", "paddy", "mansuri", "मंसूरी", "rupali", "रुपाली",
         "sonam", "सोनम", "mota dhan", "mota dhaan", "mahin", "हाइब्रिड"],
  makka: ["makka", "मक्का", "maize", "corn"],
  arhar: ["arhar", "अरहर", "tur", "toor"],
  chana: ["chana", "चना", "gram"],
  sarso: ["sarso", "सरसों", "mustard"],
};

function cropOf(text: string): string {
  const hay = (text || "").toLowerCase();
  for (const [crop, words] of Object.entries(CROPS)) {
    if (words.some((w) => hay.includes(w))) return crop;
  }
  return "";
}

// Lambda ka live mandi rate
async function fetchRate(crop: string): Promise<string> {
  const base = (process.env.LAMBDA_BASE_URL || "").replace(/\/$/, "");
  if (!base || !crop) return "";
  const url = `${base}/voice/rate?crop=${encodeURIComponent(crop)}`;
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (process.env.VOICE_API_KEY) headers["X-API-Key"] = process.env.VOICE_API_KEY;
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 6000);
    const res = await fetch(url, { headers, signal: controller.signal });
    clearTimeout(timer);
    if (!res.ok) return "";
    const data: any = await res.json();
    const line =
      data?.line || data?.speak || data?.answer ||
      (data?.rate ? `${crop}: ₹${data.rate}/quintal` : "");
    return typeof line === "string" ? line.trim() : "";
  } catch {
    return "";
  }
}

function intentOf(text: string): string {
  const hay = (text || "").toLowerCase();
  for (const [category, words] of Object.entries(INTENTS)) {
    if (words.some((w) => hay.includes(w))) return category;
  }
  return "";
}

// Phase 2C-2 (SEC-16): pehle CORS '*' tha aur function bina auth ka — koi bhi internet se
// KB questions pooch kar answers nikal sakta tha. Ab origin env se, aur SUPPORT_KEY set ho
// to header lazmi.
const ALLOWED_ORIGIN = (Deno.env.get("SUPPORT_CORS_ORIGIN") ?? "").trim();

const CORS: Record<string, string> = {
  "Access-Control-Allow-Headers": "Content-Type,Authorization,x-support-key",
  "Access-Control-Allow-Methods": "POST,GET,OPTIONS",
  "Content-Type": "application/json",
  ...(ALLOWED_ORIGIN ? { "Access-Control-Allow-Origin": ALLOWED_ORIGIN, Vary: "Origin" } : {}),
};

function authOk(request: Request): boolean {
  const expected = (Deno.env.get("SUPPORT_KEY") ?? "").trim();
  if (!expected) return true;   // key set nahi — purana behaviour (README me set karna likha hai)
  const url = new URL(request.url);
  const given = (request.headers.get("x-support-key") ?? url.searchParams.get("key") ?? "").trim();
  return given === expected;
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: CORS });
}

function tokens(text: string): Set<string> {
  const words = (text || "")
    .toLowerCase()
    .replace(/[^a-z0-9\u0900-\u097F\s]/g, " ")
    .split(/\s+/)
    .filter((w) => w.length > 2 && !STOPWORDS.has(w));
  return new Set(words);
}

function digits(value: unknown): string {
  const d = String(value ?? "").replace(/\D/g, "");
  if (d.length === 10) return "91" + d;
  if (d.length === 11 && d.startsWith("0")) return "91" + d.slice(1);
  return d;
}

type Entry = {
  id: number;
  question: string | null;
  answer: string | null;
  category: string | null;
  source: string | null;
  tags: string | null;
  priority: number | null;
};

async function rank(question: string) {
  const { rows } = await pool.query<Entry>(
    `SELECT id, question, answer, category, source, tags, priority
       FROM kb_entries
      WHERE COALESCE(active, 1) = 1
      ORDER BY priority DESC, id DESC
      LIMIT 500`,
  );

  const wanted = tokens(question);
  const intent = intentOf(question);
  const usable = rows.filter(
    (row) => !META_QUESTIONS.includes((row.question ?? "").toLowerCase().trim()),
  );

  const scored = usable
    .map((row) => {
      const qTokens = tokens(row.question ?? "");
      const aTokens = tokens(row.answer ?? "");
      const tTokens = tokens(row.tags ?? "");

      let qHits = 0;
      let aHits = 0;
      let tHits = 0;
      for (const word of wanted) {
        if (qTokens.has(word)) qHits += 1;
        if (aTokens.has(word)) aHits += 1;
        if (tTokens.has(word)) tHits += 1;
      }

      // sawaal ke shabd > tags > jawab ke shabd
      let score = qHits * 30 + tHits * 18 + aHits * 8;

      // mudda match: usi category ki entry aage
      if (intent && (row.category ?? "") === intent) score += 22;

      // do alag shabd match na hon to jawab nahi (ek aam shabd par galat jawab na jaye)
      const distinct = qHits + tHits;
      if (distinct < 1) score = 0;
      const intentHit = Boolean(intent) && (row.category ?? "") === intent;
      if (distinct === 1 && qHits === 0 && !intentHit) score = Math.min(score, 12);

      if (score < 20) return { ...row, score: 0 };
      return { ...row, score: score + (row.priority ?? 0) };
    })
    .filter((row) => row.score > 0)
    .sort((a, b) => b.score - a.score);

  return scored;
}

/**
 * Chat ka log — apni alag table me (support_queries).
 * call manager ki `enquiries` table me KABHI nahi likhna: wo call/enquiry ka
 * record hai, chat bot ka nahi.
 */
async function logChat(question: string, phone: string, answered: boolean, source: string) {
  const stamp = new Date().toISOString();
  try {
    const { rows } = await pool.query<{ id: number }>(
      `INSERT INTO support_queries (phone, question, answered, source, created_at)
       VALUES ($1, $2, $3, $4, $5)
       RETURNING id`,
      [phone || "", question.slice(0, 600), answered, source || "", stamp],
    );
    return rows[0]?.id ?? null;
  } catch {
    return null;   // log fail ho to jawab rokna nahi
  }
}

export default {
  async fetch(request: Request): Promise<Response> {
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
    if (!authOk(request)) return json({ ok: false, error: "support key galat hai" }, 401);

    if (request.method === "GET") {
      const { rows } = await pool.query<{ n: string }>(
        "SELECT COUNT(*)::text AS n FROM kb_entries WHERE COALESCE(active, 1) = 1",
      );
      return json({
        ok: true,
        function: "answer-support-questions",
        kb_entries: Number(rows[0]?.n ?? 0),
        database: Boolean(process.env.DATABASE_URL),
      });
    }

    if (request.method !== "POST") return json({ error: "POST chahiye" }, 405);

    let body: any;
    try {
      body = await request.json();
    } catch {
      return json({ error: "JSON body galat hai" }, 400);
    }

    const question = String(body?.question ?? body?.query ?? "").trim();
    if (!question) return json({ error: "question khaali hai" }, 400);

    const phone = digits(body?.phone);
    const top = Math.min(Math.max(Number(body?.top ?? 3), 1), 5);

    try {
      // rate poochha ho (ya sirf crop ka naam) to Lambda se live rate lo
      const crop = cropOf(question);
      const priceAsk = crop && (intentOf(question) === "price" || tokens(question).size <= 2);
      if (priceAsk) {
        const live = await fetchRate(crop);
        if (live) {
          return json({
            answered: true, answer: live, source: "lambda_rate",
            category: "price", intent: "price", score: 100,
            alternatives: [], enquiry_id: null,
          });
        }
        // rate service na mile to galat definition na dein — saaf batao
        const enquiryId = await logChat(question, phone, false, "rate_unavailable");
        return json({
          answered: false, answer: "", source: "", category: "price",
          intent: "price", score: 0, alternatives: [], chat_log_id: enquiryId,
          note: "rate_service_unavailable",
        });
      }

      const matches = await rank(question);
      if (matches.length === 0) {
        const enquiryId = await logChat(question, phone, false, "no_kb_match");
        return json({
          answered: false,
          answer: "",
          source: "",
          category: "",
          score: 0,
          alternatives: [],
          chat_log_id: enquiryId,
          note: "KB me jawab nahi mila (chat log me darj)",
        });
      }

      const best = matches[0];
      return json({
        answered: true,
        answer: best.answer ?? "",
        source: best.source ?? "",
        category: best.category ?? "",
        intent: intentOf(question),
        score: best.score,
        chat_log_id: await logChat(question, phone, true, best.source ?? ""),
        alternatives: matches.slice(1, top).map((row) => ({
          question: row.question,
          answer: row.answer,
          category: row.category,
          score: row.score,
        })),
        enquiry_id: null,
      });
    } catch (error) {
      // Phase 2C-2 (SEC-16): DB error ka poora text (connection string, SQL) client ko nahi.
      // Console me poora, client ko sirf ref.
      const ref = Math.random().toString(36).slice(2, 10);
      console.error("support function error", ref, String(error).slice(0, 500));
      return json({ ok: false, error: "server_error", ref }, 500);
    }
  },
};
