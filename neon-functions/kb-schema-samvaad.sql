-- RGT Gola Gaddi — KB mapping for Samvaad agent (v19 tools table)
-- Asli tools: get_rate, list_crops, get_info, get_farmer, save_lead, save_query,
--             save_farmer, geocode_village, get_weather_forecast,
--             receipt_status, account_info, lookup_account
-- (account_info_2 / receipt_status_2 / save_farmer_2 retries hain — wahi slug use karte hain)
--
-- Chalane ka tarika:
--   psql "$DATABASE_URL" -f neon-functions/kb-schema.sql            (structure)
--   psql "$DATABASE_URL" -f neon-functions/kb-schema-samvaad.sql    (yeh file)

-- ---------------------------------------------------------------- 1. registry
DELETE FROM kb_tools;

INSERT INTO kb_tools (tool_name, description, category, needs_phone, needs_input) VALUES
  ('get_rate',              'Aaj ka mandi rate (crop/variety wise)',        'price',         FALSE, 'crop'),
  ('list_crops',            'Kaunse crop ke rate available hain',          'availability',  FALSE, NULL),
  ('get_info',              'Timing, address, buying terms, payment',      'general',       FALSE, 'topic'),
  ('get_farmer',            'Farmer record mobile se',                     'farmer',        TRUE,  NULL),
  ('save_lead',             'Naya lead: naam, mobile, crop, quintal',      'lead',          TRUE,  'name, crop, quantity'),
  ('save_query',            'Sawaal follow-up: mobile, intent, summary',   'query',         TRUE,  'intent, summary'),
  ('save_farmer',           'Farmer record save: naam, pata, mobile',      'farmer',        TRUE,  'name, address'),
  ('geocode_village',       'Gaon ka lat/long nikalna',                    'weather',       FALSE, 'village'),
  ('get_weather_forecast',  'Mausam + 3 din ka barish forecast',           'weather',       FALSE, NULL),
  ('receipt_status',        'Rasid/token ka status',                       'receipt',       TRUE,  'token'),
  ('account_info',          'Account (KB-XXXXXX) ya mobile se hisaab',     'account',       TRUE,  'account_code'),
  ('lookup_account',        'Mobile se account confirm',                   'account',       TRUE,  NULL)
ON CONFLICT (tool_name) DO UPDATE
  SET description = EXCLUDED.description, category = EXCLUDED.category,
      needs_phone = EXCLUDED.needs_phone, needs_input = EXCLUDED.needs_input;

-- ---------------------------------------------------------------- 2. entries
-- Live rate / weather / receipt / account ka data tools se aata hai — KB me sirf
-- woh baatein hain jo har call me same rehti hain (policy, process, timing).
DELETE FROM kb_entries WHERE source IN ('samvaad', 'seed', 'schema');

INSERT INTO kb_entries
  (source, category, tool_name, question, answer, answer_short, keywords, priority, active, created_at, updated_at)
VALUES
-- ======================= get_info: timing / address =======================
('samvaad', 'general', 'get_info', 'mandi ka timing kya hai',
 'Mandi subah 6 baje se dopahar 2 baje tak chalti hai. Tulai (weighment) 6 se 12 baje tak hoti hai — jaldi aane par line kam lagti hai.',
 'Mandi 6 AM se 2 PM, tulai 6-12.', 'timing,samay,khulta,band', 10, 1, now(), now()),

('samvaad', 'general', 'get_info', 'mandi kahan hai',
 'RGT Mandi Godi, Gola Gaddi — main road par hai. Highway se aate hi mandi ka rasta mil jata hai.',
 'Gola Gaddi, main road par.', 'address,kahan,location,pata', 10, 1, now(), now()),

-- ======================= get_info: buying terms ==========================
('samvaad', 'general', 'get_info', 'net rate kya hota hai',
 'Net rate woh hai jo kharidar kaat aur kharcha nikalne ke baad aapke haath me aata hai. Boli wale rate se net rate kam hota hai.',
 'Net rate = kaat aur kharcha nikalne ke baad.', 'net,bhav,rate', 9, 1, now(), now()),

('samvaad', 'general', 'get_info', 'kharcha kitna lagta hai',
 'Kharcha (commission aur labour) maal ke hisaab se lagta hai. Aaj ka exact kharcha aapki rasid par likha aata hai — usi se pura hisaab saaf rehta hai.',
 'Kharcha rasid par likha aata hai.', 'kharcha,commission,labour', 9, 1, now(), now()),

('samvaad', 'general', 'get_info', 'deposit kitna lagta hai',
 'Deposit maal ke bhaav ka ek hissa hota hai jo pehle jama hota hai aur baad me hisaab me adjust ho jata hai. Deposit ki rasid sambhal kar rakhein.',
 'Deposit baad me adjust hota hai.', 'deposit,jama,advance', 9, 1, now(), now()),

('samvaad', 'general', 'get_info', 'jhaari ka kya matlab hai',
 'Jhaari ka matlab hai maal ki chhan-tulai — bori kholne, saaf karne aur naapne ka kaam. Jhaari ke baad hi final weight aur rate banta hai.',
 'Jhaari = chhan-tulai, phir final weight.', 'jhaari,chhanta,tulai', 8, 1, now(), now()),

-- ======================= get_info: payment process =======================
('samvaad', 'general', 'get_info', 'payment kab milta hai',
 'Maal jama hone ke baad payment 2-3 kaam ke din me account me aa jata hai. Payment UPI, NEFT ya cheque se hota hai.',
 'Payment 2-3 din me account me.', 'payment,paisa,account', 10, 1, now(), now()),

('samvaad', 'general', 'get_info', 'payment kaise aata hai',
 'Payment seedha bank account me NEFT se, ya UPI par, ya cheque se milta hai. Aap batayein kaunsa tareeka theek rahega.',
 'NEFT, UPI ya cheque se.', 'payment,mode,bank,upi', 9, 1, now(), now()),

-- ======================= get_info: what to bring =========================
('samvaad', 'general', 'get_info', 'mandi me kya le kar aana hai',
 'Aadhaar card, mobile number, fasal ki boriyan aur (agar ho) purani rasid le kar aayein. Aadhaar se record jaldi banta hai.',
 'Aadhaar, mobile, boriyan, rasid.', 'kya,lana,bring,document', 9, 1, now(), now()),

-- ======================= get_info: deposit sale ==========================
('samvaad', 'general', 'get_info', 'deposit sale kya hai',
 'Deposit sale me aap maal mandi me rakh kar baad me bech sakte hain — rate badhne ka intezaar kar sakte hain. Maal godown me rehta hai, charge per bori per din lagta hai.',
 'Maal rakh kar baad me bech sakte hain.', 'deposit,sale,godown,rakhna', 8, 1, now(), now()),

('samvaad', 'general', 'get_info', 'godown ka charge kitna hai',
 'Godown charge per bori per din lagta hai. Maal jitne din rahega utna hi charge banega — nikalte samay hisaab hota hai.',
 'Godown charge per bori per din.', 'godown,charge,bhandaar', 8, 1, now(), now()),

-- ============================ get_rate / list_crops ======================
('samvaad', 'price', 'get_rate', 'rate kaise pata chalega',
 'Crop ka naam batayein — गेहूं, धान (महीन, मंसूरी, मोटा धान, हाइब्रिड धान, रुपाली धान, सोनम धान), मक्का या अरहर. Aaj ka mandi rate, min-max aur ek line ka bhav main bata dunga.',
 'Crop ka naam batayein, aaj ka rate bata dunga.', 'rate,bhav,mandi,crop,गेहूं,धान,मक्का,अरहर,मंसूरी,रुपाली,सोनम,महीन,हाइब्रिड', 10, 1, now(), now()),

('samvaad', 'price', 'get_rate', 'rate kis hisaab se lagta hai',
 'Rate fasal ki quality, nami aur mandi ki aavak par depend karta hai. Saaf aur sookha maal par sabse achha rate milta hai.',
 'Quality aur nami par rate depend karta hai.', 'rate,quality,nami', 9, 1, now(), now()),

('samvaad', 'availability', 'list_crops', 'kaunsi faslon ka rate hai',
 'गेहूं, धान (महीन, मंसूरी, मोटा धान, हाइब्रिड धान, रुपाली धान, सोनम धान), मक्का और अरहर — in sabka rate system me hai. Aapki fasal kaunsi hai?',
 'गेहूं, धान, मक्का, अरहर — sab available.', 'crop,fasal,list,गेहूं,धान,मक्का,अरहर,मंसूरी,रुपाली,सोनम,महीन,हाइब्रिड,मोटा धान', 10, 1, now(), now()),

-- ============================ receipt / account ==========================
('samvaad', 'receipt', 'receipt_status', 'rasid ka status kaise dekhein',
 'Token number ya jo mobile number se maal jama kiya tha, wo batayein — main rasid ka status, bori, weight, payable aur paid sab bata dunga.',
 'Token ya mobile number batayein.', 'rasid,token,status,receipt', 10, 1, now(), now()),

('samvaad', 'account', 'account_info', 'account ka hisaab kaise dekhein',
 'Account code (KB- se shuru) ya mobile number batayein — total quintal, amount, paid aur balance bata dunga.',
 'Account code ya mobile batayein.', 'account,hisaab,balance,khata', 10, 1, now(), now()),

('samvaad', 'account', 'lookup_account', 'mera khata kya hai',
 'Aapka mobile number se khata dekh leta hoon — naam confirm karke hisaab bata dunga.',
 'Mobile se khata dekh rahe hain.', 'khata,account,mobile', 9, 1, now(), now()),

-- ============================== documents / account =======================
('samvaad', 'documents', 'get_info', 'registry ke liye kya chahiye',
 'Registry ke liye chahiye: sale deed, khatauni, naksha, NOC, Aadhaar card, PAN card aur do photo. Poora set office team taiyar kar deti hai.',
 'Sale deed, khatauni, naksha, NOC, Aadhaar, PAN, photo.', 'registry,document,kagaz,रजिस्ट्री,कागज', 10, 1, now(), now()),

('samvaad', 'documents', 'get_info', 'registry kab hoti hai',
 'Documents jama karne ke 15 din ke andar registry sub-registrar office me ho jati hai. Stamp duty aur registration charge alag lagta hai.',
 '15 din me registry, stamp duty alag.', 'registry,kab,stamp duty,रजिस्ट्री', 9, 1, now(), now()),

('samvaad', 'documents', 'get_info', 'kya documents lagenge',
 'Aadhaar, PAN, khatauni, naksha, NOC aur sale deed — yeh chahiye. Registry ke samay do photo bhi lagti hain.',
 'Aadhaar, PAN, khatauni, naksha, NOC, sale deed.', 'document,kya,lagenge,कागज,दस्तावेज', 9, 1, now(), now()),

('samvaad', 'account', 'account_info', 'mera balance kitna hai',
 'Account code (KB- se shuru) ya mobile number batayein — main total quintal, amount, paid aur balance bata dunga.',
 'Account code ya mobile batayein.', 'balance,bakaya,baaki,बकाया,खाता', 10, 1, now(), now()),

-- ================================ lead / farmer ==========================
('samvaad', 'lead', 'save_lead', 'naya lead kaise bane',
 'Naam, mobile number, fasal aur kitne quintal — yeh char cheezein batane par lead ban jata hai, team baad me call karti hai.',
 'Naam, mobile, fasal, quintal chahiye.', 'lead,naya,booking', 10, 1, now(), now()),

('samvaad', 'farmer', 'save_farmer', 'kisan ka record kaise bane',
 'Naam, pata (gaon) aur mobile number — teen cheezein confirm hone par record ban jata hai, agli baar number se khud khul jayega.',
 'Naam, gaon, mobile se record banta hai.', 'farmer,kisan,record,registration', 9, 1, now(), now()),

-- ================================ weather ================================
('samvaad', 'weather', 'get_weather_forecast', 'mausam ka haal kya hai',
 'Gaon ka naam batayein — main abhi ka mausam aur agle 3 din ki barish ka anumaan bata dunga. Barish zyada ho to maal dhoop me rakhne ki salah dunga.',
 'Gaon ka naam batayein, forecast bata dunga.', 'mausam,weather,barish,forecast', 9, 1, now(), now()),

-- ================================ query ==================================
('samvaad', 'query', 'save_query', 'sawaal kahan jayega',
 'Aapka sawaal darj ho jata hai — team 24 ghante me call karke jawab deti hai.',
 'Team 24 ghante me call karegi.', 'query,sawaal,followup', 10, 1, now(), now());

-- tool ke liye prompt wali entries customer ke jawab nahi hain — band kar do
UPDATE kb_entries SET active = 0, updated_at = now()
WHERE question IN ('rate kaise pata chalega', 'kaunsi faslon ka rate hai',
                   'rate kis hisaab se lagta hai');

-- ---------------------------------------------------------------- 3. check
SELECT t.tool_name, t.category, COUNT(k.id) AS entries
FROM kb_tools t
LEFT JOIN kb_entries k
  ON k.category = t.category
 AND COALESCE(k.active, 1) = 1
 AND (k.tool_name IS NULL OR k.tool_name = t.tool_name)
GROUP BY t.tool_name, t.category
ORDER BY t.tool_name;
