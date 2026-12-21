-- RGT Gola Gaddi — Knowledge Base seed data
-- Neon SQL Editor me poora paste karke Run karein, ya:
--   psql "$DATABASE_URL" -f neon-functions/seed-kb.sql
--
-- DHYAN: rate/payment ke aankde SAMPLE hain (₹1,850 per sqft etc.).
-- Apne asli rate se replace karne ke liye UPDATE chala dein:
--   UPDATE kb_entries SET answer = '...' WHERE question = '40x60 plot ka rate kya hai';

-- purana seed hata dein (sirf demo rows, manual entries ko chhod kar)
DELETE FROM kb_entries WHERE source IN ('seed', 'demo');

INSERT INTO kb_entries (source, category, question, answer, tags, priority, active, created_at, updated_at)
VALUES
-- ---------------------------------------------------------------- price
('seed', 'price', '40x60 plot ka rate kya hai',
 '40x60 (2400 sqft) plot ka rate ₹1,850 per sqft hai, total lagbhag ₹44.4 lakh. Corner plot par 5% extra lagta hai.',
 'rate,price,40x60,2400', 10, 1, now(), now()),

('seed', 'price', '50x80 plot ka rate kya hai',
 '50x80 (4000 sqft) plot ka rate ₹1,950 per sqft hai, total lagbhag ₹78 lakh.',
 'rate,price,50x80,4000', 9, 1, now(), now()),

('seed', 'price', '30x50 plot ka rate kya hai',
 '30x50 (1500 sqft) plot ka rate ₹1,650 per sqft hai, total lagbhag ₹24.75 lakh.',
 'rate,price,30x50,1500', 8, 1, now(), now()),

('seed', 'price', 'booking par kitna discount milta hai',
 'Full payment par 3% discount, ya 60 din ke andar registry karane par 2% discount milta hai. Ye offer limited plots par hai.',
 'discount,booking,offer', 7, 1, now(), now()),

('seed', 'price', 'registry ka kharcha kitna hai',
 'Registry ka stamp duty aur registration charge lagbhag 7.5% hota hai (male buyer). Female buyer par 6.5% lagta hai. Yeh kharcha alag se dena hota hai.',
 'registry,stamp duty,kharcha', 6, 1, now(), now()),

-- ---------------------------------------------------------- availability
('seed', 'availability', 'kaunse plot available hain',
 'Phase-2 me 15 plots available hain — 30x50 (6), 40x60 (6), 50x80 (3). Phase-1 me sirf 2 corner plots bache hain.',
 'availability,available,plot', 10, 1, now(), now()),

('seed', 'availability', 'possession kab milega',
 'Ready possession plots turant registry ke baad mil jate hain. Naye Phase-2 me possession registry ke 6 mahine baad milti hai.',
 'possession,delivery', 8, 1, now(), now()),

('seed', 'availability', 'corner plot available hai',
 'Abhi 3 corner plots available hain — 2 Phase-1 me (40x60, 50x80) aur 1 Phase-2 me (30x50). Corner par 5% extra rate lagta hai.',
 'corner,availability', 7, 1, now(), now()),

-- -------------------------------------------------------------- location
('seed', 'location', 'office kahan hai',
 'Office: RGT Gola Gaddi, Main Highway Road, Telhara, Nalanda, Bihar. Highway se 200 meter andar, RGT board se saaf pata chal jata hai.',
 'office,address,location', 10, 1, now(), now()),

('seed', 'location', 'office ka timing kya hai',
 'Office Somvar se Shanivar, subah 10 baje se shaam 7 baje tak khula rehta hai. Ravivar band rehta hai, par site visit phone par fix ho sakta hai.',
 'timing,office,hours', 9, 1, now(), now()),

('seed', 'location', 'site visit kaise karun',
 'Site visit ke liye office call karein ya isi number par batayein — hum free pickup aur drop ki suvidha dete hain. Visit Somvar se Shanivar, 10 AM se 5 PM.',
 'site visit,visit,location', 9, 1, now(), now()),

('seed', 'location', 'project kahan hai',
 'Project Gola Gaddi me Main Highway Road ke paas hai — school, hospital aur mandi teeno 2-3 km ke andar hain.',
 'project,location,nearby', 8, 1, now(), now()),

-- ------------------------------------------------------------- documents
('seed', 'documents', 'registry kab hoti hai',
 'Registry sub-registrar office me hoti hai. Documents jama karne ke 15 din ke andar registry ho jati hai.',
 'registry,document', 10, 1, now(), now()),

('seed', 'documents', 'kaunse documents lagte hain',
 'Registry ke liye chahiye: sale deed, khatauni, naksha, NOC, Aadhaar card, PAN card aur 2 photo. Sab office team taiyar kar deti hai.',
 'documents,paper,kagaz', 9, 1, now(), now()),

('seed', 'documents', 'registry kis naam par ho sakti hai',
 'Registry buyer ke naam par hoti hai — pati-patni dono ke naam par joint bhi ho sakti hai. Minor ke naam par registry ke liye guardian chahiye.',
 'registry,name,joint', 7, 1, now(), now()),

('seed', 'documents', 'plot ka naksha mil sakta hai',
 'Naksha aur approved layout office me dekh sakte hain, copy registry ke samay di jati hai.',
 'naksha,layout,map', 6, 1, now(), now()),

-- --------------------------------------------------------------- payment
('seed', 'payment', 'payment kaise karein',
 'Payment UPI, NEFT ya cheque se ho sakta hai. Cheque RGT Gola Gaddi ke naam par ho. Har payment ki rasid turant milti hai.',
 'payment,upi,cheque,neft', 9, 1, now(), now()),

('seed', 'payment', 'kist me plot mil sakta hai',
 'Haan, 12 mahine tak ki kist uplabdh hai — 30% booking par, baaki 12 mahine me. Kist par 12% saalana byaj lagta hai.',
 'kist,emi,installment', 8, 1, now(), now()),

('seed', 'payment', 'loan mil sakta hai',
 'SBI, HDFC aur Bank of India se plot loan milta hai — 70% tak, 15 saal tak. Office loan documents me madad karta hai.',
 'loan,bank,finance', 8, 1, now(), now()),

('seed', 'payment', 'booking ke baad paisa wapas milega',
 'Booking cancel karne par 30 din ke andar 90% rashi wapas mil jati hai; 10% processing charge katta hai.',
 'refund,cancel,booking', 6, 1, now(), now()),

-- --------------------------------------------------------------- booking
('seed', 'booking', 'booking kaise hoti hai',
 'Booking ke liye ₹51,000 token dena hota hai, jo total amount me adjust ho jata hai. Token ke baad plot 30 din ke liye hold ho jata hai.',
 'booking,token,advance', 10, 1, now(), now()),

('seed', 'booking', 'booking ke liye kya chahiye',
 'Booking ke liye sirf Aadhaar card, mobile number aur token amount chahiye. Baaki documents registry ke samay lagte hain.',
 'booking,document,token', 8, 1, now(), now()),

('seed', 'booking', 'kitne din me registry karani hoti hai',
 'Token ke baad 30 din ke andar agreement, aur uske 15 din me registry. Kul milakar lagbhag 45 din.',
 'booking,registry,timeline', 7, 1, now(), now()),

-- ------------------------------------------------------------- complaint
('seed', 'complaint', 'shikayat kahan karein',
 'Shikayat isi number par bata dein ya office me likh kar dein — 48 ghante me samadhan ki koshish hoti hai.',
 'complaint,shikayat,problem', 7, 1, now(), now()),

-- --------------------------------------------------------------- general
('seed', 'general', 'aap kaun hain',
 'Yeh RGT Gola Gaddi ka official enquiry number hai. RGT Group — Telhara, Nalanda, Bihar.',
 'about,rgt,who', 8, 1, now(), now()),

('seed', 'general', 'RGT group ke aur kaunse kaam hain',
 'RGT Group ke paas RGT The Smart Choice, RGT Mandi Godi, RGT Modern Hospital, RGT World School, Velvet Crown Marriage Hall, Bhojpatra Notebook aur RGT Nexus Hub bhi hain.',
 'rgt,group,brands', 6, 1, now(), now()),

('seed', 'general', 'plot me boundary wall hai',
 'Haan, har plot char diwar (boundary) ke saath diya jata hai. Internal road, street light aur drainage development ke saath aata hai.',
 'boundary,development,road', 6, 1, now(), now()),

('seed', 'general', 'registry ke baad maintenance charge hai',
 'Plot par koi monthly maintenance charge nahi hai. Common area ke liye saalana ₹2,000 nominal charge hota hai.',
 'maintenance,charge', 5, 1, now(), now());

-- ------------------------------------------------------- sample customers
-- (asli Khatabook data sync hone tak test ke liye; apne numbers se replace karein)
INSERT INTO customers (phone, name, source, call_count, outstanding, created_at)
VALUES
  ('919812345678', 'Sample Customer', 'seed', 1, 15250, now()),
  ('919700112233', 'Sample Buyer 2', 'seed', 0, 0, now())
ON CONFLICT (phone) DO NOTHING;

-- check
SELECT category, COUNT(*) AS entries FROM kb_entries WHERE COALESCE(active, 1) = 1 GROUP BY category ORDER BY category;
