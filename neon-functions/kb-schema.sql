-- RGT — KB schema for Samvaad (Sarvam) agent tools
-- Neon SQL Editor me poora paste karke Run karein.
--   psql "$DATABASE_URL" -f neon-functions/kb-schema.sql
--
-- Kaam: kb_entries ko tool-aware banata hai — har entry ko ek tool se jodta hai,
-- aur tool -> jawab ka view deta hai. Tool list aane par sirf kb_tools ki rows
-- aur entries bharne hain, structure ready hai.

-- ---------------------------------------------------------------- 1. columns
ALTER TABLE kb_entries ADD COLUMN IF NOT EXISTS tool_name  TEXT;
ALTER TABLE kb_entries ADD COLUMN IF NOT EXISTS intent     TEXT;
ALTER TABLE kb_entries ADD COLUMN IF NOT EXISTS keywords   TEXT;
ALTER TABLE kb_entries ADD COLUMN IF NOT EXISTS answer_short TEXT;
ALTER TABLE kb_entries ADD COLUMN IF NOT EXISTS lang       TEXT DEFAULT 'hi';

CREATE INDEX IF NOT EXISTS idx_kb_tool     ON kb_entries (tool_name);
CREATE INDEX IF NOT EXISTS idx_kb_category ON kb_entries (category);
CREATE INDEX IF NOT EXISTS idx_kb_active   ON kb_entries (active);

-- ---------------------------------------------------------------- 2. tools
-- Samvaad agent ke tools ka registry. tool_name wahi rakhein jo Samvaad me hai.
CREATE TABLE IF NOT EXISTS kb_tools (
    tool_name    TEXT PRIMARY KEY,
    description  TEXT,
    category     TEXT,                      -- kb_entries.category se match
    needs_phone  BOOLEAN DEFAULT FALSE,     -- caller ka number chahiye?
    needs_input  TEXT,                      -- extra input (jaise size, amount)
    created_at   TIMESTAMPTZ DEFAULT now()
);

-- ---------------------------------------------------------------- 3. view
CREATE OR REPLACE VIEW v_tool_answers AS
SELECT
    t.tool_name,
    t.description,
    k.id          AS kb_id,
    k.category,
    k.question,
    k.answer,
    k.answer_short,
    k.priority
FROM kb_tools t
JOIN kb_entries k
  ON k.category = t.category
 AND COALESCE(k.active, 1) = 1
 AND (k.tool_name IS NULL OR k.tool_name = t.tool_name)
ORDER BY t.tool_name, k.priority DESC, k.id DESC;

-- ---------------------------------------------------------------- 4. registry
-- Neeche wale 10 tools abhi rgt-mcp me live hain. Samvaad ka asli list aane par
-- yahan tool_name badal dein / rows add karein.
INSERT INTO kb_tools (tool_name, description, category, needs_phone, needs_input) VALUES
  ('plot_rate',            'Plot ka rate / kimat',                    'price',        FALSE, 'size'),
  ('plot_inventory',       'Kaunse plot available, possession',       'availability', FALSE, 'size'),
  ('office_info',          'Office address, timing, site visit',      'location',     FALSE, NULL),
  ('documents_checklist',  'Registry, kagaz, documents',              'documents',    FALSE, NULL),
  ('payment_plan',         'Kist / EMI ka hisaab',                    'payment',      FALSE, 'amount, months'),
  ('customer_balance',     'Pending balance',                         'payment',      TRUE,  NULL),
  ('customer_history',     'Purani calls / enquiry',                  'general',      TRUE,  NULL),
  ('site_visit_booking',   'Site visit ka time fix',                  'location',     TRUE,  'date, time'),
  ('save_query',           'Jawab na mile to sawaal darj',            'general',      TRUE,  'question'),
  ('handoff_to_human',     'Team ko callback',                        'general',      TRUE,  'reason')
ON CONFLICT (tool_name) DO UPDATE
  SET description = EXCLUDED.description,
      category    = EXCLUDED.category,
      needs_phone = EXCLUDED.needs_phone,
      needs_input = EXCLUDED.needs_input;

-- ---------------------------------------------------------------- 5. entries
-- Har tool ke liye kam se kam ek entry. tool_name bharne se entry us tool par
-- filter ho jati hai (same category ke doosre tool me nahi jayegi).
INSERT INTO kb_entries
  (source, category, tool_name, question, answer, answer_short, keywords, priority, active, created_at, updated_at)
VALUES
  ('schema', 'price', 'plot_rate', 'plot ka rate kya hai',
   'Rate plot ke size par depend karta hai — 30x50 ₹1,650, 40x60 ₹1,850, 50x80 ₹1,950 per sqft. Aap kaunsa size dekh rahe hain?',
   'Rate size par depend karta hai.', 'rate,price,kimat', 10, 1, now(), now()),

  ('schema', 'availability', 'plot_inventory', 'kaunse plot available hain',
   'Phase-2 me 15 plots available hain — 30x50 (6), 40x60 (6), 50x80 (3).',
   'Phase-2 me 15 plots available.', 'available,plot,possession', 10, 1, now(), now()),

  ('schema', 'location', 'office_info', 'office kahan hai',
   'Office: RGT Gola Gaddi, Main Highway Road, Telhara, Nalanda, Bihar.',
   'Telhara, Nalanda — Main Highway Road.', 'office,address,location', 10, 1, now(), now()),

  ('schema', 'documents', 'documents_checklist', 'registry ke liye kya chahiye',
   'Registry ke liye: sale deed, khatauni, naksha, NOC, Aadhaar, PAN aur 2 photo. Registry 15 din me ho jati hai.',
   'Sale deed, khatauni, naksha, NOC, Aadhaar, PAN.', 'registry,document,kagaz', 10, 1, now(), now()),

  ('schema', 'payment', 'payment_plan', 'kist kitni banegi',
   'Kist total amount aur mahino par depend karti hai — jaise ₹44.4 lakh 12 mahine me ₹3.7 lakh per mahina.',
   'Kist amount aur months se banti hai.', 'kist,emi,installment', 10, 1, now(), now()),

  ('schema', 'payment', 'customer_balance', 'mera balance kitna hai',
   'Aapka pending balance system se check karke batata hoon.',
   'Balance check kar rahe hain.', 'balance,pending,baaki', 10, 1, now(), now()),

  ('schema', 'general', 'customer_history', 'pehle baat hui thi',
   'Aapki purani baat-cheet dekh leta hoon.',
   'Purani calls dekh rahe hain.', 'history,pehle,baat', 10, 1, now(), now()),

  ('schema', 'location', 'site_visit_booking', 'site visit kab ho sakta hai',
   'Site visit Somvar se Shanivar, 10 AM se 5 PM. Pickup aur drop free hai.',
   'Visit 10 AM se 5 PM, free pickup.', 'visit,site,booking', 10, 1, now(), now()),

  ('schema', 'general', 'save_query', 'jawab nahi mila',
   'Sawaal darj kar diya — team 24 ghante me call karegi.',
   'Team call karegi.', 'query,sawaal,open', 10, 1, now(), now()),

  ('schema', 'general', 'handoff_to_human', 'team se baat karni hai',
   'Aapko team se jod raha hoon — Shubh ji jaldi call karenge.',
   'Team call karegi.', 'team,callback,human', 10, 1, now(), now());

-- ---------------------------------------------------------------- 6. check
SELECT t.tool_name, t.category, COUNT(k.id) AS entries
FROM kb_tools t
LEFT JOIN kb_entries k ON k.category = t.category AND COALESCE(k.active, 1) = 1
GROUP BY t.tool_name, t.category
ORDER BY t.tool_name;

-- chat bot ka apna log — call manager ki enquiries table se alag
CREATE TABLE IF NOT EXISTS support_queries (
    id SERIAL PRIMARY KEY,
    phone TEXT,
    question TEXT,
    answered BOOLEAN DEFAULT FALSE,
    source TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_support_queries_created ON support_queries (created_at);
