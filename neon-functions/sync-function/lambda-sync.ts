/**
 * Webhook — Lambda (DynamoDB) se aaya data Postgres me idempotent tarike se likhta hai.
 *
 * POST /  { entity: "account" | "entry" | "payment", data: {...} }
 * Header: x-khatabook-key: <SERVICE_KEY>
 *
 * ext_id ke zariye duplicate entry nahi banti (dobar delivery safe hai).
 */
import { Pool } from "pg";

// @neon/functions ki zaroorat nahi — Neon ka `pg` pool seedha chalta hai.
// (Yeh line deploy fail karti thi: Cannot find module "@neon/functions")
const pool = new Pool({
  connectionString: process.env.DATABASE_URL,
  max: 5,
  idleTimeoutMillis: 10_000,
  connectionTimeoutMillis: 5_000,
});

function unauth(msg: string, status = 401) {
  return Response.json({ ok: false, message: msg }, { status });
}

export default {
  async fetch(request: Request): Promise<Response> {
    if (request.method !== "POST") return unauth("POST chahiye", 405);

    const expected = process.env.SERVICE_KEY || "";
    const given = request.headers.get("x-khatabook-key") || "";
    if (!expected || given !== expected) return unauth("service key galat");

    let body: any;
    try {
      body = await request.json();
    } catch {
      return unauth("JSON galat", 400);
    }

    const entity = String(body?.entity || "").toLowerCase();
    const data = body?.data || {};
    const client = await pool.connect();

    try {
      if (entity === "account") {
        const extId = String(data.id || data.accountId || "");
        if (!extId) return unauth("account id chahiye", 400);

        await client.query(
          `insert into kb_accounts
             (code, type, name, address, mobile, crop, scheme, status, created_by, ext_id, source)
           values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,'LAMBDA')
           on conflict (ext_id) do update set
             name = excluded.name, address = excluded.address, mobile = excluded.mobile,
             crop = excluded.crop, scheme = excluded.scheme, status = excluded.status`,
          [
            data.code || extId.slice(0, 24),
            String(data.type || "KISAAN").toUpperCase(),
            data.name || "",
            data.address || "",
            data.mobile || "",
            data.crop || "",
            String(data.scheme || "CURRENT").toUpperCase(),
            String(data.status || "PENDING").toUpperCase(),
            data.createdBy || "",
            extId,
          ],
        );
        await log(client, "account", extId, "OK");
        return Response.json({ ok: true, entity, extId });
      }

      if (entity === "entry") {
        const extId = String(data.id || data.entryId || "");
        const accountExt = String(data.account_id || data.accountId || "");
        if (!extId || !accountExt) return unauth("entry/account id chahiye", 400);

        const { rows: acc } = await client.query(
          `select id from kb_accounts where ext_id = $1`, [accountExt],
        );
        if (!acc.length) return unauth("khata pehle sync karein", 409);

        await client.query(
          `insert into kb_entries
             (account_id, entry_date, crop, scheme, quintal, rate, amount, vehicle, purja_url, kaata_url, ext_id, source)
           values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,'LAMBDA')
           on conflict (ext_id) do update set
             quintal = excluded.quintal, rate = excluded.rate, amount = excluded.amount,
             vehicle = excluded.vehicle, purja_url = excluded.purja_url`,
          [
            acc[0].id,
            data.entry_date || data.date || new Date().toISOString().slice(0, 10),
            data.crop || "",
            String(data.scheme || "CURRENT").toUpperCase(),
            Number(data.quintal || 0),
            Number(data.rate || 0),
            Number(data.amount || 0),
            data.vehicle || "",
            data.purja_url || data.purjaKey || "",
            data.kaata_url || data.kaataSlipKey || "",
            extId,
          ],
        );
        await log(client, "entry", extId, "OK");
        return Response.json({ ok: true, entity, extId });
      }

      if (entity === "payment") {
        const extId = String(data.id || data.paymentId || "");
        const accountExt = String(data.account_id || data.accountId || "");
        if (!extId || !accountExt) return unauth("payment/account id chahiye", 400);

        const { rows: acc } = await client.query(
          `select id from kb_accounts where ext_id = $1`, [accountExt],
        );
        if (!acc.length) return unauth("khata pehle sync karein", 409);

        await client.query(
          `insert into kb_payments
             (account_id, pay_date, amount, mode, status, ext_id, source)
           values ($1,$2,$3,$4,$5,$6,'LAMBDA')
           on conflict (ext_id) do update set
             amount = excluded.amount, status = excluded.status`,
          [
            acc[0].id,
            data.pay_date || data.date || new Date().toISOString().slice(0, 10),
            Number(data.amount || 0),
            data.mode || "CASH",
            String(data.status || "PENDING").toUpperCase(),
            extId,
          ],
        );
        await log(client, "payment", extId, "OK");
        return Response.json({ ok: true, entity, extId });
      }

      return unauth("entity samajh nahi aaya: " + entity, 400);
    } catch (err: any) {
      await log(client, entity || "unknown", "", "FAIL", String(err?.message || err)).catch(() => {});
      return Response.json({ ok: false, error: String(err?.message || err) }, { status: 500 });
    } finally {
      client.release();
    }
  },
};

async function log(client: any, entity: string, ref: string, status: string, msg = "") {
  await client.query(
    `insert into kb_sync_log (direction, entity, ref_id, status, message)
     values ('IN', $1, $2, $3, $4)`,
    [entity, ref, status, msg.slice(0, 300)],
  );
}
