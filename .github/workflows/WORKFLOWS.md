# GitHub Actions workflows — setup

Chaar workflow, teen kaam: **test → Neon schema → backend deploy → APK build**.

| File | Kab chalta hai | Kaam |
|---|---|---|
| `backend-ci.yml` | push/PR (app, tests badle) | Postgres service par tests + Docker image build + container smoke test |
| `neon-schema.yml` | `app/schema.sql` badle, ya manual | Neon par schema apply + tables verify |
| `deploy-backend.yml` | push to `main`, ya manual | GHCR par image push → Render deploy hook → `/api/health` check |
| `flutter-apk.yml` | `mobile/` badle, tag release, ya manual | Release APK build → artifact (tag par release me attach) |

## 1. Files kahan daalein

Repo me yeh paths (folder na ho to GitHub khud bana deta hai):

```
.github/workflows/backend-ci.yml
.github/workflows/neon-schema.yml
.github/workflows/deploy-backend.yml
.github/workflows/flutter-apk.yml
tests/conftest.py          <- replace (DATABASE_URL support)
mobile/lib/main.dart       <- replace (API_BASE dart-define)
```

Web UI se: **Add file → Create new file** → naam me poora path likhein
(`.github/workflows/backend-ci.yml`) → content paste → commit.

## 2. Secrets (Settings → Secrets and variables → Actions → Secrets)

| Secret | Zaroori? | Kaam |
|---|---|---|
| `DATABASE_URL` | **haan** | Neon pooled connection string (schema apply) |
| `RENDER_DEPLOY_HOOK` | deploy ke liye | Render → Service → Settings → Deploy Hook URL |
| `GITHUB_TOKEN` | automatic | GHCR push ke liye built-in |

## 3. Variables (wahi page → Variables tab)

| Variable | Example | Kaam |
|---|---|---|
| `APP_BASE_URL` | `https://calls.yourdomain.com` | health check + APK ka default server |

## 4. Pehli baar chalane ka order

1. `DATABASE_URL` secret daalein
2. Actions → **Neon schema** → Run workflow → `confirm` me `yes` → schema ban jayega
3. Actions → **Backend CI** → Run workflow (tests + image)
4. Render par service banayein (Docker, repo se) → deploy hook copy → `RENDER_DEPLOY_HOOK` secret me daalein
5. `APP_BASE_URL` variable daalein
6. Actions → **Deploy backend** → Run workflow
7. Actions → **Flutter APK** → Run workflow → artifact se APK download

## 5. Dhyaan dein

- `flutter analyze` abhi **non-blocking** hai (app pehli baar build ho rahi hai). Pehla successful build ke baad `continue-on-error: true` hata dein.
- APK **unsigned** hai (debug keystore). Play Store ke liye signing key chahiye — bata dein, keystore workflow jod dunga.
- Render free instance 15 min idle par sota hai; health check ke baad pehla request slow ho sakta hai.
- `neon-schema.yml` **manual confirm** maangta hai, taaki galti se production schema na chale.
- Workflow me koi secret hardcode nahi hai — sab `secrets.*` / `vars.*` se aata hai.
