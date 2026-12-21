-- RGT Gola Gaddi — KB mapping for Samvaad agent "Conversation Agent 9397" (v19)
-- Agent ke asli 6 HTTP tools ke hisaab se (Screenshot: Tools tab)
--
--   Get Rate     -> live mandi rate (Lambda se aata hai)
--   List Crops   -> kis crop ka rate hai
--   Get Info     -> topic ki jaankari
--   Get Farmer   -> farmer record lookup
--   Save Lead    -> naya lead save
--   Save Query   -> caller ka sawaal save
--
-- Chalane ka tarika: psql "$DATABASE_URL" -f neon-functions/kb-schema-samvaad.sql
-- (pehle neon-functions/kb-schema.sql chala lein — wahi kb_tools/v_tool_answers banata hai)

-- ---------------------------------------------------------------- 1. registry
-- purane plot-tool naam hata dein (agent inhe use nahi karta)
DELETE FROM kb_tools WHERE tool_name IN (
  'plot_rate', 'plot_inventory', 'office_info', 'documents_checklist',
  'payment_plan', 'customer_balance', 'customer_history',
  'site_visit_booking', 'handoff_to_human'
);

INSERT INTO kb_tools (tool_name, description, category, needs_phone, needs_input) VALUES
  ('get_rate',   'Aaj ka mandi rate (crop wise)',        'price',        FALSE, 'crop'),
  ('list_crops', 'Kaunse crop ke rate available hain',   'availability', FALSE, NULL),
  ('get_info',   'Topic ki jaankari (mandi, godown)',    'general',      FALSE, 'topic'),
  ('get_farmer', 'Farmer ka purana record',              'farmer',       TRUE,  NULL),
  ('save_lead',  'Naya lead save (naam, gaon, fasal)',   'lead',         TRUE,  'name, crop'),
  ('save_query', 'Caller ka sawaal follow-up ke liye',   'query',        TRUE,  'question')
ON CONFLICT (tool_name) DO UPDATE
  SET description = EXCLUDED.description,
      category    = EXCLUDED.category,
      needs_phone = EXCLUDED.needs_phone,
      needs_input = EXCLUDED.needs_input;

-- ---------------------------------------------------------------- 2. entries
-- NOTE: live rate KB me nahi rakhe — wo Get Rate tool Lambda se laata hai.
-- KB me sirf woh baatein hain jo har call me same rehti hain.
DELETE FROM kb_entries WHERE source IN ('samvaad', 'seed', 'schema');

INSERT INTO kb_entries
  (source, category, tool_name, question, answer, answer_short, keywords, priority, active, created_at, updated_at)
VALUES
-- ---------------- get_rate (rate kaise kaam karta hai, rate nahi)
('samvaad', 'price', 'get_rate', 'rate kaise pata chalega',
 'Crop ka rate roz mandi bhav ke hisaab se badalta hai — main aapki fasal ka aaj ka rate bata sakta hoon, bas crop ka naam batayein.',
 'Crop ka naam batayein, aaj ka rate bata dunga.', 'rate,bhav,mandi,crop', 10, 1, now(), now()),

('samvaad', 'price', 'get_rate', 'rate kis hisaab se lagta hai',
 'Rate fasal ki quality, nami (moisture) aur mandi me aaj ki demand par depend karta hai. Saaf aur sookha maal par sabse achha rate milta hai.',
 'Quality aur nami par rate depend karta hai.', 'rate,quality,nami', 9, 1, now(), now()),

('samvaad', 'price', 'get_rate', 'rate me kami kyun hui',
 'Rate mandi ki aavak (supply) par depend karta hai — jab zyada maal aata hai to rate girta hai. Aaj ka exact rate main tool se bata deta hoon.',
 'Supply zyada hone par rate girta hai.', 'rate,kami,supply', 8, 1, now(), now()),

-- ---------------- list_crops
('samvaad', 'availability', 'list_crops', 'kaunsi faslon ka rate hai',
 'Gehu, dhan, makka, sarso, arhar, chana aur masoor — in sabka rate system me hai. Aapki fasal kaunsi hai?',
 'Gehu, dhan, makka, sarso, arhar, chana, masoor.', 'crop,fasal,list', 10, 1, now(), now()),

-- ---------------- get_info
('samvaad', 'general', 'get_info', 'mandi ka timing kya hai',
 'Mandi subah 6 baje se dopahar 2 baje tak chalti hai. Maal tulai (weighing) 6 se 12 baje tak hoti hai — jaldi aane par line kam lagti hai.',
 'Mandi 6 AM se 2 PM, tulai 6-12.', 'timing,mandi,samay', 10, 1, now(), now()),

('samvaad', 'general', 'get_info', 'godown ka charge kitna hai',
 'Godown me rakhne ka charge per bori per din lagta hai. Maal jitne din rahega utna hi charge banega — nikalte samay hisaab hota hai.',
 'Godown charge per bori per din.', 'godown,charge,bhandaar', 9, 1, now(), now()),

('samvaad', 'general', 'get_info', 'pickup kaise hota hai',
 'Aapke gaon se pickup ho sakta hai — office ko ek din pehle batana hota hai, taaki gaadi ka intezaam ho sake.',
 'Pickup ke liye ek din pehle batayein.', 'pickup,gaadi,transport', 9, 1, now(), now()),

('samvaad', 'general', 'get_info', 'payment kab milta hai',
 'Maal jama hone ke baad payment 2-3 kaam ke din me account me aa jata hai. Payment UPI, NEFT ya cheque se hota hai.',
 'Payment 2-3 din me account me.', 'payment,paisa,account', 9, 1, now(), now()),

('samvaad', 'general', 'get_info', 'token kya hota hai',
 'Maal jama karte samay aapko ek token milta hai — usi token se rasid aur payment ka status pata chalta hai. Token sambhal kar rakhein.',
 'Token se rasid aur payment pata chalta hai.', 'token,rasid,receipt', 8, 1, now(), now()),

('samvaad', 'general', 'get_info', 'kaat (deduction) kyun hota hai',
 'Nami (moisture), kachra aur dana tootne par kaat hota hai. Saaf aur sookha maal rakhne par kaat kam lagta hai.',
 'Nami aur kachre par kaat lagta hai.', 'kaat,deduction,nami', 8, 1, now(), now()),

('samvaad', 'general', 'get_info', 'mandi kahan hai',
 'RGT Mandi Godi, Gola Gaddi — main road par hai. Gaon se aane par highway se seedha mandi ka rasta hai.',
 'Gola Gaddi, main road par.', 'mandi,kahan,address', 8, 1, now(), now()),

('samvaad', 'general', 'get_info', 'fasal ki quality kaise sudhare',
 'Katayi ke baad maal ko chhan kar, sookha karke aur bori me saaf rakhne se rate achha milta hai. Geela maal turant na bhejein.',
 'Chhan kar, sookha karke bhejein.', 'quality,tip,salah', 6, 1, now(), now()),

-- ---------------- get_farmer (lookup, sirf fallback text)
('samvaad', 'farmer', 'get_farmer', 'purana kisan record',
 'Aapka purana record number se dekh leta hoon — naam aur gaon confirm karne ke liye.',
 'Number se record dekh rahe hain.', 'farmer,kisan,record', 10, 1, now(), now()),

-- ---------------- save_lead
('samvaad', 'lead', 'save_lead', 'naya lead kaise bane',
 'Naam, gaon, fasal aur mobile number — yeh char cheezein batane par lead ban jata hai, team baad me call karti hai.',
 'Naam, gaon, fasal, number chahiye.', 'lead,naya,registration', 10, 1, now(), now()),

-- ---------------- save_query
('samvaad', 'query', 'save_query', 'sawaal kahan jayega',
 'Aapka sawaal darj ho jata hai aur team 24 ghante me call karke jawab deti hai.',
 'Team 24 ghante me call karegi.', 'query,sawaal,followup', 10, 1, now(), now());

-- ---------------------------------------------------------------- 3. check
SELECT t.tool_name, t.category, COUNT(k.id) AS entries
FROM kb_tools t
LEFT JOIN kb_entries k
  ON k.category = t.category
 AND COALESCE(k.active, 1) = 1
 AND (k.tool_name IS NULL OR k.tool_name = t.tool_name)
GROUP BY t.tool_name, t.category
ORDER BY t.tool_name;
