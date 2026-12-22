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

## EXE (single file app) banana

Sandbox/Linux se Windows `.exe` **nahi** ban sakta (PyInstaller cross-compile nahi karta).
Windows machine par ek baar yeh karein:

1. Folder me `build-exe.bat` par double-click
2. Yeh khud hi venv banata hai, PyInstaller install karta hai, aur EXE banata hai (2-3 min)
3. Ready file: `dist\RGT-Call-Manager-Console.exe`
4. Us EXE ko Desktop par copy karein — double click se console khulta hai
   (koi black window nahi, browser khud khulta hai)

Zaroorat: Python 3.10+ (python.org, "Add Python to PATH" tick).

EXE me kya-kya bundle hota hai: app + UI + logo + icon + tkinter file picker.
Backend phir bhi Render par hi rehta hai (EXE sirf console hai, data wahi rehta hai).

### Python nahi hai to?

`build-exe.bat` khud install karne ki koshish karta hai:
1. Pehle `winget` se Python 3.12 (`winget install -e --id Python.Python.3.12`)
2. Na ho to python.org se official installer download karke **silent install** karta hai
   (`PrependPath=1`, tkinter + pip included)
3. Phir venv + PyInstaller chalta hai

Agar company network install rokta hai, to manual:
python.org → Python 3.12 → install karte waqt **"Add python.exe to PATH"** tick → phir `build-exe.bat`.

## EXE crash ho raha hai? (diagnosis)

EXE me console nahi hota, isliye error chhup jata hai. Ab log + error box dono hain:

1. **Log file**: `%LOCALAPPDATA%\RGTConsole\console.log`
   - Har startup line yahan likhi jati hai (port, static path, crash stack)
2. **Error box**: crash par Windows ka message box khud khulta hai, usme log ka path bhi hota hai
3. **Debug build**: `build-exe-debug.bat` chala kar `RGT-Call-Manager-Console-DEBUG.exe` banayein —
   isme black window rehti hai aur poora traceback dikhta hai

Common wajah:

| Wajah | Fix |
|---|---|
| Port 8770 busy | app khud 8771-8782 tak try karta hai (ab automatic) |
| Static files exe me nahi | spec me datas me `static/*` — rebuild karein |
| uvicorn module missing | spec me `collect_submodules` — rebuild karein |
| Antivirus ne block kiya | exe ko folder me rakhein, Windows Defender me allow karein |
| Purani exe chal rahi | Task Manager me "RGT-Call-Manager-Console" band karein |

## EXE khul hi nahi raha (koi window nahi)

1. `dist\RGT-Call-Manager-Console-DEBUG.exe` chalayein — isme black window rehti hai,
   asli error wahan dikhega
2. Log dekhein: `%LOCALAPPDATA%\RGTConsole\console.log`
3. Task Manager me purani `RGT-Call-Manager-Console` band karein (port 8770 block ho sakta hai)
4. Browser manually kholein: `http://127.0.0.1:8770` (ya 8771, 8772 — port busy ho to app agla leta hai)
5. Antivirus/Defender exe ko block kar sakta hai — folder ko allow karein
