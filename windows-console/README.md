# RGT Call Manager — Windows Console

Windows ke liye wide-scope console. Android app "kahin se dekhne" ke liye hai;
**yeh console daily kaam karne ke liye** — calls, enquiries, outbound plan,
MCP bridge, KB training, users, exports, print.

## Chalane ka tareeka

1. Python 3.10+ install ho (python.org se, "Add Python to PATH" tick karein)
2. Is folder me `run.bat` par double-click
3. Pehli baar virtual env + packages install honge (~1 min)
4. Browser khud khulega: `http://127.0.0.1:8770`
5. Username `admin` + apna password daalein

Backend default: `https://rgt-call-manager.onrender.com`
Doosra backend: `set RGT_BACKEND=https://...` phir `python app.py`

## Windows ki extra freedom (jo Android app me nahi thi)

| Feature | Kaise |
|---|---|
| Native file picker | KB training → PDF / CSV / Audio upload (Windows dialog) |
| CSV export | Dashboard/Settings me buttons (Excel me seedha khulta hai) |
| Print | Ctrl+P — calls/enquiries/plan ka print view |
| Keyboard shortcuts | 1…8 = tabs, F5 = refresh |
| Auto-refresh | Settings me on/off (30s) |
| Wide layout | 1500px tak grid — ek nazar me poora data |
| Multi-window | Browser ke tabs/Windows — alag-alag screen side by side |
| Local proxy | Backend ka cookie console ke paas rehta hai (browser me key nahi) |

## Screens

| Tab | Kya |
|---|---|
| 1 Dashboard | KPI cards, quick actions, exports |
| 2 Calls | inbound/outbound list + detail (transcript, summary, recording, instruction) |
| 3 Enquiries | App se aayi / Call se aayi / Sab (filter) |
| 4 Outbound plan | Plan AI, per-call prompt + call |
| 5 MCP | Samvaad / rgt-mcp / DB status, display ID, dry-run |
| 6 KB training | Drafts approve/reject + PDF/CSV/audio upload |
| 7 Users | admin + executive list |
| 8 Settings | auto-refresh, exports, system info |

## Troubleshooting

| Problem | Fix |
|---|---|
| `python` not found | Python install karein, PATH me add karein |
| Login fail | Backend par username/password check karein |
| File dialog nahi khula | Python me `tkinter` hona chahiye (Windows installer me default hota hai) |
| Backend so raha hai | Console 45s tak wait karta hai; Render free cold start |
