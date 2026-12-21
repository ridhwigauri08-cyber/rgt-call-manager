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

function intentOf(text: string): string {
  const hay = (text || "").toLowerCase();
  for (const [category, words] of Object.entries(INTENTS)) {
    if (words.some((w) => hay.includes(w))) return category;
  }
  return "";
}

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "Content-Type,Authorization",
  "Access-Control-Allow-Methods": "POST,GET,OPTIONS",
  "Content-Type": "application/json",
};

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

  const scored = rows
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

async function logEnquiry(question: string, phone: string) {
  const stamp = new Date().toISOString();
  const { rows } = await pool.query<{ id: number }>(
    `INSERT INTO enquiries (source, phone, query_text, status, created_at, updated_at)
     VALUES ('neon_function', $1, $2, 'open', $3, $3)
     RETURNING id`,
    [phone || "0000000000", question.slice(0, 600), stamp],
  );
  return rows[0]?.id ?? null;
}

export default {
  async fetch(request: Request): Promise<Response> {
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });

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
      const matches = await rank(question);
      if (matches.length === 0) {
        const enquiryId = await logEnquiry(question, phone);
        return json({
          answered: false,
          answer: "",
          source: "",
          category: "",
          score: 0,
          alternatives: [],
          enquiry_id: enquiryId,
          note: "KB me jawab nahi mila — open query darj kar di",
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
        alternatives: matches.slice(1, top).map((row) => ({
          question: row.question,
          answer: row.answer,
          category: row.category,
          score: row.score,
        })),
        enquiry_id: null,
      });
    } catch (error) {
      return json({ error: "database_error", detail: String(error).slice(0, 300) }, 500);
    }
  },
};
