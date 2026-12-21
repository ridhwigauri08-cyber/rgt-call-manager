-- RGT Gola Gaddi — support chat bot ka NAYA knowledge base (reset + rebuild)
-- Samvaad agent "Shubh" ke tools ke hisaab se (get_rate, list_crops, get_info,
-- get_farmer, save_lead, save_query, save_farmer, geocode_village,
-- get_weather_forecast, receipt_status, account_info, lookup_account)
--
-- Chalane ka tarika:
--   psql "$DATABASE_URL" -f neon-functions/kb-reset-samvaad.sql
--
-- DHYAN: yeh purani KB hata deta hai (kb_entries + kb_tools reset).

BEGIN;

DELETE FROM kb_tools;
DELETE FROM kb_entries;

-- ------------------------------------------------------------------ tools
INSERT INTO kb_tools (tool_name, description, category, needs_phone, needs_input) VALUES
  ('get_rate',             'Aaj ka mandi rate (crop wise)',            'price',        FALSE, 'crop'),
  ('list_crops',           'Kaunse crop ke rate hain',                 'availability', FALSE, NULL),
  ('get_info',             'Timing, address, buying terms, payment',   'general',      FALSE, 'topic'),
  ('get_farmer',           'Farmer record mobile se',                  'farmer',       TRUE,  NULL),
  ('save_lead',            'Naya lead (naam, mobile, fasal, quintal)', 'lead',         TRUE,  'name, crop, quantity'),
  ('save_query',           'Sawaal follow-up ke liye',                 'query',        TRUE,  'intent, summary'),
  ('save_farmer',          'Farmer record save',                       'farmer',       TRUE,  'name, address'),
  ('geocode_village',      'Gaon ka lat/long',                         'weather',      FALSE, 'village'),
  ('get_weather_forecast', 'Mausam + 3 din barish',                    'weather',      FALSE, NULL),
  ('receipt_status',       'Rasid / token ka status',                  'receipt',      TRUE,  'token'),
  ('account_info',         'Account (KB-XXXXXX) ya mobile se hisaab',  'account',      TRUE,  'account_code'),
  ('lookup_account',       'Mobile se account confirm',                'account',      TRUE,  NULL)
ON CONFLICT (tool_name) DO NOTHING;

-- ------------------------------------------------------------- kb entries
INSERT INTO kb_entries
  (source, category, question, answer, tags, priority, active, created_at, updated_at)
VALUES
-- ================== timing / address (get_info) ==================
('samvaad', 'general', 'mandi ka timing kya hai',
 'Mandi subah 6 baje se dopahar 2 baje tak chalti hai. Tulai (weighment) subah 6 se dopahar 12 baje tak hoti hai — jaldi aane par line kam lagti hai.',
 'timing,samay,khulta,band,टाइमिंग,समय', 10, 1, now(), now()),

('samvaad', 'general', 'mandi kahan hai',
 'RGT Mandi Godi, Gola Gaddi — main road par hai. Highway se aate hi mandi ka rasta mil jata hai, RGT board se pata chal jata hai.',
 'address,kahan,location,pata,कहाँ,पता', 10, 1, now(), now()),

('samvaad', 'general', 'mandi ka pata batao',
 'RGT Mandi Godi, Gola Gaddi, Telhara, Nalanda, Bihar — main highway road par. Google Maps par "RGT Mandi Godi" search kar lein.',
 'pata,address,direction', 9, 1, now(), now()),

-- ================== buying terms (get_info) ==================
('samvaad', 'general', 'net rate kya hota hai',
 'Net rate woh hota hai jo kharidar kaat aur kharcha nikalne ke baad aapke haath me aata hai. Boli wale rate se net rate kam hota hai.',
 'net,rate,bhav', 9, 1, now(), now()),

('samvaad', 'general', 'kharcha kitna lagta hai',
 'Kharcha (commission aur labour) maal ke hisaab se lagta hai. Aaj ka exact kharcha aapki rasid par likha aata hai — usi se poora hisaab saaf rehta hai.',
 'kharcha,commission,labour,खर्च', 9, 1, now(), now()),

('samvaad', 'general', 'deposit kitna lagta hai',
 'Deposit maal ke bhaav ka ek hissa hota hai jo pehle jama hota hai aur baad me hisaab me adjust ho jata hai. Deposit ki rasid sambhal kar rakhein.',
 'deposit,jama,advance,डिपॉजिट', 9, 1, now(), now()),

('samvaad', 'general', 'jhaari ka kya matlab hai',
 'Jhaari ka matlab hai maal ki chhan-tulai — bori kholna, saaf karna aur naapna. Jhaari ke baad hi final weight aur rate banta hai.',
 'jhaari,chhanta,tulai,झाड़ी', 8, 1, now(), now()),

-- ================== payment (get_info) ==================
('samvaad', 'general', 'payment kab milega',
 'Maal jama hone ke baad payment 2-3 kaam ke din me account me aa jata hai. Payment UPI, NEFT ya cheque se hota hai.',
 'payment,paisa,account,भुगतान,पैसा', 10, 1, now(), now()),

('samvaad', 'general', 'payment kaise hota hai',
 'Payment seedha bank account me NEFT se, ya UPI par, ya cheque se milta hai. Aap batayein kaunsa tareeka theek rahega, wahi note kar lenge.',
 'payment,mode,bank,upi,cheque', 9, 1, now(), now()),

('samvaad', 'general', 'paisa cash me mil sakta hai',
 'Bade amount cash me nahi diye jate — NEFT/UPI/cheque se account me aata hai, taaki rasid aur record saaf rahe. Chhote hisaab par office se baat kar sakte hain.',
 'cash,paisa,payment', 7, 1, now(), now()),

-- ================== what to bring / deposit sale ==================
('samvaad', 'general', 'mandi me kya le kar aana hai',
 'Aadhaar card, mobile number, fasal ki boriyan aur purani rasid (agar ho) le kar aayein. Aadhaar se record jaldi banta hai.',
 'kya,lana,bring,document,क्या,लाना', 9, 1, now(), now()),

('samvaad', 'general', 'deposit sale kya hai',
 'Deposit sale me aap maal mandi me rakh kar baad me bech sakte hain — rate badhne ka intezaar kar sakte hain. Maal godown me rehta hai, charge per bori per din lagta hai.',
 'deposit,sale,godown,रखना', 8, 1, now(), now()),

('samvaad', 'general', 'godown ka charge kitna hai',
 'Godown me rakhne ka charge per bori per din lagta hai. Maal jitne din rahega utna hi charge banega — nikalte samay hisaab hota hai.',
 'godown,charge,bhandaar,गोदाम', 8, 1, now(), now()),

-- ================== quality / weighment ==================
('samvaad', 'general', 'kaat kyun lagta hai',
 'Nami (moisture), kachra aur dana tootne par kaat lagta hai. Saaf aur sookha maal rakhne par kaat kam lagta hai aur rate achha milta hai.',
 'kaat,deduction,nami,कट', 8, 1, now(), now()),

('samvaad', 'general', 'tulai kaise hoti hai',
 'Tulai electronic kanta par hoti hai, bori khol kar check hoti hai. Aap chahein to tulai ke waqt khud maujood rah sakte hain.',
 'tulai,weight,kanta,तुलाई', 8, 1, now(), now()),

('samvaad', 'general', 'fasal ki quality kaise sudhare',
 'Katayi ke baad maal chhan kar, sookha karke aur saaf bori me rakhne se rate achha milta hai. Geela maal turant na bhejein.',
 'quality,tip,salah,गुणवत्ता', 7, 1, now(), now()),

-- ================== rate (get_rate) ==================
('samvaad', 'price', 'aaj ka rate kya hai',
 'Crop ka naam batayein — gehun, dhan (mahin/mansuri/mota/hybrid/rupali/sonam), makka ya arhar. Aaj ka min-max rate aur ek line ka bhav main bata dunga.',
 'rate,bhav,mandi,भाव,रेट', 10, 1, now(), now()),

('samvaad', 'price', 'rate kis hisaab se lagta hai',
 'Rate fasal ki quality, nami aur mandi me aaj ki aavak (supply) par depend karta hai. Saaf aur sookha maal par sabse achha rate milta hai.',
 'rate,quality,supply', 8, 1, now(), now()),

-- ================== crops (list_crops) ==================
('samvaad', 'availability', 'kaunsi faslon ka rate hai',
 'Gehun, dhan (mahin, mansuri, mota, hybrid, rupali, sonam), makka, arhar, chana aur sarso — in sabka rate system me hai. Aapki fasal kaunsi hai?',
 'crop,fasal,list,फसल', 10, 1, now(), now()),

-- ================== receipt / account ==================
('samvaad', 'receipt', 'rasid ka status kaise dekhein',
 'Token number ya jo mobile number se maal jama kiya tha, wo batayein — main rasid ka status, bori, weight, payable aur paid sab bata dunga.',
 'rasid,token,status,रसीद,टोकन', 10, 1, now(), now()),

('samvaad', 'receipt', 'token kya hota hai',
 'Maal jama karte samay ek token number milta hai — usi se rasid aur payment ka status pata chalta hai. Token sambhal kar rakhein.',
 'token,rasid,receipt', 9, 1, now(), now()),

('samvaad', 'account', 'mera balance kitna hai',
 'Account code (KB- se shuru) ya mobile number batayein — main total quintal, amount, paid aur balance bata dunga.',
 'balance,bakaya,baaki,बकाया,खाता', 10, 1, now(), now()),

('samvaad', 'account', 'mera khata kya hai',
 'Mobile number se khata dekh leta hoon — naam confirm karke poori detail bata dunga.',
 'khata,account,mobile', 9, 1, now(), now()),

-- ================== documents / registry ==================
('samvaad', 'documents', 'registry ke liye kya chahiye',
 'Registry ke liye chahiye: sale deed, khatauni, naksha, NOC, Aadhaar card, PAN card aur do photo. Poora set office team taiyar kar deti hai.',
 'registry,document,kagaz,रजिस्ट्री,कागज', 9, 1, now(), now()),

('samvaad', 'documents', 'registry kab hoti hai',
 'Documents jama karne ke 15 din ke andar registry sub-registrar office me ho jati hai. Stamp duty aur registration charge alag lagta hai.',
 'registry,kab,stamp duty', 8, 1, now(), now()),

-- ================== weather ==================
('samvaad', 'weather', 'mausam ka haal kya hai',
 'Gaon ka naam batayein — main abhi ka mausam aur agle 3 din ki barish ka anumaan bata dunga. Barish zyada ho to maal dhoop me rakhne ki salah dunga.',
 'mausam,weather,barish,मौसम', 9, 1, now(), now()),

-- ================== lead / farmer / query ==================
('samvaad', 'lead', 'naya lead kaise bane',
 'Naam, mobile number, fasal aur kitne quintal — yeh char cheezein batane par lead ban jata hai, team baad me call karti hai.',
 'lead,naya,booking', 9, 1, now(), now()),

('samvaad', 'farmer', 'kisan ka record kaise bane',
 'Naam, pata (gaon) aur mobile number — teen cheezein confirm hone par record ban jata hai, agli baar number se khud khul jayega.',
 'farmer,kisan,record', 8, 1, now(), now()),

('samvaad', 'query', 'sawaal kahan jayega',
 'Aapka sawaal darj ho jata hai — team 24 ghante me call karke jawab deti hai.',
 'query,sawaal,followup', 9, 1, now(), now()),

-- ================== complaint ==================
('samvaad', 'complaint', 'shikayat kahan karein',
 'Shikayat isi number par bata dein ya office me likh kar dein — 48 ghante me samadhan ki koshish hoti hai.',
 'complaint,shikayat,problem,शिकायत', 8, 1, now(), now());

COMMIT;

-- check
SELECT category, COUNT(*) AS entries FROM kb_entries WHERE active = 1 GROUP BY category ORDER BY category;
