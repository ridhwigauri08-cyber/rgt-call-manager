# Mobile app (Flutter) — Shubh ke liye

Backend wahi hai jo repo root me hai (`app/`), yeh sirf phone app hai.

## Kya karta hai
| Tab | Kaam |
|---|---|
| Dashboard | inbound calls, answer rate, missed, outbound pending, topic breakdown |
| Calls | call list + detail (topic, duration, summary, recording URL) |
| Plan | outbound plan: priority, jawab, script, status update |
| Enquiries | open queries, wahin se jawab likhna (KB + outbound call me judta hai) |

Login wahi admin username/password hai jo dashboard par hai (session cookie).

## Chalana
```bash
cd mobile
flutter pub get
flutter run --dart-define=API_BASE=https://calls.yourdomain.com
```
Server URL app ke login screen par bhi daal sakte hain — save ho jata hai.

## Build
```bash
flutter build apk --release          # Android (kisan/admin jaise native apps)
flutter build appbundle --release    # Play Store ke liye
```

## Backend endpoints jo use hote hain
| Method | Path | Kaam |
|---|---|---|
| POST | `/login` | session cookie |
| GET | `/api/stats` | dashboard numbers |
| GET | `/api/calls?days=30` | call list |
| GET | `/api/plan` | outbound plan |
| POST | `/api/plan/{id}/status` | status update |
| GET | `/api/enquiries` | enquiry inbox |
| POST | `/api/enquiries/{id}/answer` | jawab save |

> Yeh app sandbox me **compile nahi hui** (Flutter SDK wahan nahi hai). `flutter analyze`
> chala kar pehli baar build karein; error aaye to bhej dein, theek kar dunga.

## Server URL (login screen)

App kholne par pehli line me backend ka URL daalein — jaise
`https://rgt-call-manager.onrender.com` (bina `/mcp`, bina trailing slash).
URL save ho jata hai; agli baar sirf password maangega.

> Release APK me `INTERNET` permission build ke waqt add hoti hai
> (`.github/workflows/flutter-apk.yml`), warna "Failed host lookup" aata hai.

## v3 features

| Feature | Kahan |
|---|---|
| Branding + logo | login screen, app bar, About |
| 2-card dashboard | Home tab |
| KB add / delete / upload (CSV-XLSX) | More → Knowledge Base |
| Call audio upload (Sarvam STT) | More → Call audio upload |
| Team (admin + executive, password change) | More → Team |
| Instructions / About | More |
| Data reset (admin only) | More → Data reset |

## Build note

Release build me lint disabled hai (plugin lint crash), INTERNET permission auto add hoti hai.
