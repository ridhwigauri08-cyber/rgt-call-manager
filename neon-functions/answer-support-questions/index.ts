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

// @neon/functions optional hai — deploy ke waqt package na mile to bhi chale
const pool = new Pool({ connectionString: process.env.DATABASE_URL, max: 3 });
try {
  const neonFns: any = await import("@neon/functions");
  if (typeof neonFns?.attachDatabasePool === "function") {
    neonFns.attachDatabasePool(pool);
  }
} catch {
  // local/other runtime — pool normally band ho jayega
}

const STOPWORDS = new Set([
  "hai", "ka", "ki", "ke", "ko", "me", "mein", "se", "par", "aur", "the",
  "a", "an", "of", "for", "is", "to", "kya", "hota", "hoti", "kitna", "kitne",
]);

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
      WHERE active = 1
      ORDER BY priority DESC, id DESC
      LIMIT 500`,
  );

  const wanted = tokens(question);
  const scored = rows
    .map((row) => {
      const hay = tokens(
        `${row.question ?? ""} ${row.answer ?? ""} ${row.tags ?? ""} ${row.category ?? ""}`,
      );
      let overlap = 0;
      for (const word of wanted) if (hay.has(word)) overlap += 1;
      const relevance = overlap * 10;
      // ek aam shabd par jawab nahi — kam se kam 2 match
      if (relevance < 20) return { ...row, score: 0 };
      return { ...row, score: relevance + (row.priority ?? 0) };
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
        "SELECT COUNT(*)::text AS n FROM kb_entries WHERE active = 1",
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
