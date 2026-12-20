# Is content ko GitHub repo me daalna

Repo: `https://github.com/ridhwigauri08-cyber/rgt-call-manager` (public)

Abhi repo me **purana v2.0.0** nested folder (`rgt-call-manager/`) me pada hai. Neeche diye
tareeke se naya content root par aa jayega.

---

## Tarika 1 — laptop se push (recommended)

```bash
# 1. zip extract karein, us folder me jaayein
cd rgt-call-manager-repo

# 2. purana repo clone karein (agar pehle se nahi hai)
git clone https://github.com/ridhwigauri08-cyber/rgt-call-manager.git
cd rgt-call-manager

# 3. purana nested folder hata dein
git rm -r --cached rgt-call-manager 2>/dev/null
rm -rf rgt-call-manager

# 4. naya content copy karein (zip ke andar ka sab kuch)
cp -r ../rgt-call-manager-repo/. .

# 5. commit + push
git add -A
git commit -m "Call manager v2.1.0: Neon Postgres + Flutter app + deploy guide"
git push origin main
```

---

## Tarika 2 — GitHub web UI (bina terminal)

1. Repo → `rgt-call-manager` folder → **Delete directory** (purana version hata dein).
2. **Add file → Upload files** → zip extract karke **folder ke andar ka sab kuch** drag karein
   (folder khud nahi, uske andar ki files — `app/`, `mobile/`, `DEPLOY.md`, `Dockerfile` ...).
3. Commit message: `v2.1.0 Neon + Flutter + deploy guide` → **Commit changes**.

> GitHub web upload me `.github/` aur khali folders nahi jaate — is repo me wo nahi hain,
> isliye koi dikkat nahi.

---

## Tarika 3 — GitHub App ko write permission dein

Main is repo me push nahi kar saka kyunki connected GitHub App ke paas **read-only** access hai
(`Resource not accessible by integration`, HTTP 403). Write chahiye to:

1. GitHub → **Settings → Applications → sarvam-agents → Configure**
2. Repository access me `rgt-call-manager` add karein aur **Contents: Read and write** dein.
3. Phir mujhe bolein — main seedha push kar dunga.

---

## Push ke baad check

```bash
gh repo view ridhwigauri08-cyber/rgt-call-manager --web
# root me dikhna chahiye: app/  mobile/  tests/  deploy/  DEPLOY.md  Dockerfile  README.md
```
