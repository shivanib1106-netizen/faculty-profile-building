# Deployment Checklist

> **Status: not deployed.** This checklist prepares the project for a public
> deployment and for UptimeRobot monitoring. Nothing here deploys the project
> automatically, and no public URL is assumed. Replace placeholders only after
> you buy/configure the real domains.

Use this list in order. Tick each box only when it is genuinely done.

---

## 0. Choose the deployment shape

- [ ] Frontend host chosen (for example Vercel, Netlify, Render Static Site or
      an Nginx server). Record it: `________________`.
- [ ] Backend host chosen (for example Render, Railway, Fly.io or a Linux VM).
      Record it: `________________`.
- [ ] MongoDB host chosen (MongoDB Atlas is the simplest managed option).
      Record it: `________________`.
- [ ] Planned frontend URL: `https://<FRONTEND_DOMAIN>/`.
- [ ] Planned backend URL: `https://<BACKEND_DOMAIN>/`.
- [ ] Confirm the backend will be reachable over **HTTPS**.
- [ ] Confirm the host can run a persistent Flask process (not only static
      files). The backend cannot run on a static-only host.

---

## 1. Local verification before touching production

### Backend

- [ ] Python 3.10–3.12 is available. This project was tested on **3.12.10**.
- [ ] Dependencies install:

  ```powershell
  cd C:\facultyyyy\backend
  python -m pip install -r requirements.txt
  ```

- [ ] The full test suite passes:

  ```powershell
  python -m pytest
  ```

- [ ] Health tests pass:

  ```powershell
  python -m pytest tests/test_health.py -q
  ```

- [ ] The backend starts:

  ```powershell
  python run.py
  ```

- [ ] `http://127.0.0.1:5000/health` returns HTTP 200 with:
      `{"status":"healthy","service":"Faculty Profile Builder API"}`.
- [ ] `http://127.0.0.1:5000/health/ready` returns HTTP 200 when MongoDB is
      running.
- [ ] Login, an existing protected route, score calculation and PDF report still
      work against the local API.

### Frontend

- [ ] Dependencies install:

  ```powershell
  cd C:\facultyyyy
  npm install
  ```

- [ ] The production build succeeds:

  ```powershell
  npm run build
  ```

- [ ] The built app can be previewed:

  ```powershell
  npm run preview
  ```

- [ ] The public landing page loads at `/`.
- [ ] Login works against the real Flask API.
- [ ] Refreshing a deep link (for example `/login`) works in the selected host's
      preview or with the SPA rewrite described below.

---

## 2. Generate and store secrets safely

Never reuse the development defaults. Never commit real values.

Generate two different values from the `backend/` directory:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

- [ ] `SECRET_KEY` generated and stored in the hosting provider's secret
      settings only.
- [ ] `JWT_SECRET_KEY` generated separately and stored only in the hosting
      provider's secret settings.
- [ ] Both are at least 16 characters (the generated examples are much longer).
- [ ] The real values are **not** in `README.md`, chat messages, screenshots,
      issue tickets, Git history or a committed `.env` file.
- [ ] The values were not placed in any `VITE_*` variable. Vite variables are
      embedded in the public browser bundle.

> Production startup intentionally fails if `SECRET_KEY` or `JWT_SECRET_KEY` is
> missing, still the development default, or shorter than 16 characters.

---

## 3. Backend environment variables

Set these in the backend host's environment/secret manager. Do not create a
committed production `.env`.

| Variable | Required | Safe production guidance |
| --- | --- | --- |
| `FLASK_ENV` | Yes | `production` |
| `SECRET_KEY` | Yes | Long random value, stored as a secret |
| `JWT_SECRET_KEY` | Yes | Different long random value, stored as a secret |
| `JWT_ACCESS_TOKEN_EXPIRES` | Recommended | `86400` (24 hours) or your policy |
| `MONGODB_URI` | Yes | Atlas/server URI including a dedicated app user; keep it secret |
| `MONGODB_DB` | Yes | `faculty_profile_builder` (or your chosen database name) |
| `MONGODB_CONNECT_TIMEOUT_MS` | Recommended | `5000` |
| `CORS_ORIGINS` | Yes | Exact frontend origin, e.g. `https://<FRONTEND_DOMAIN>`; no trailing slash, no `*` |
| `FRONTEND_URL` | Yes | `https://<FRONTEND_DOMAIN>` (used in reset links) |
| `UPLOAD_FOLDER` | Yes | A **persistent** disk path, e.g. `/var/data/uploads` |
| `MAX_CONTENT_LENGTH` | Recommended | `16777216` (16 MB) or your policy |
| `ALLOWED_EXTENSIONS` | Recommended | `pdf,png,jpg,jpeg` |
| `REQUIRE_VERIFIED_EVIDENCE` | Recommended | `true` for official scores |
| `REQUIRE_ACTIVITY_DOCUMENT_FOR_SUBMISSION` | Optional | `false` unless your institution requires evidence before submission |
| `PASSWORD_MIN_LENGTH` | Recommended | `8` or stronger |
| `PASSWORD_RESET_TOKEN_MINUTES` | Recommended | `30` |
| `AUTO_SEED` | Ignored in production | Production always disables automatic demo seeding |
| `FLASK_DEBUG` | Yes | `false` |
| `PORT` | Platform-provided | Do not hardcode; let the host set it |

- [ ] All required values are set in the host, not in Git.
- [ ] `CORS_ORIGINS` contains only the real frontend origin(s), not `*`.
- [ ] `FLASK_DEBUG` is `false`.
- [ ] No `VITE_USE_MOCK=true` anywhere in production.
- [ ] `UPLOAD_FOLDER` points to a persistent volume, not an ephemeral container
      filesystem.

### Why `UPLOAD_FOLDER` matters

Evidence PDFs/images are stored on disk. Many free hosting containers delete
their local filesystem on every redeploy or restart. Without a persistent disk,
uploaded evidence disappears even though MongoDB still references it. Mount a
persistent disk and set `UPLOAD_FOLDER` to a directory inside it.

---

## 4. Prepare MongoDB for production

- [ ] A production MongoDB database/cluster exists.
- [ ] A dedicated application user exists (do not use an admin user for the app).
- [ ] The user has access only to the application database.
- [ ] Network access is restricted. For Atlas, add the backend host's egress
      IPs where possible. If the host has dynamic IPs and you must allow a wider
      range, use a strong unique password and review the risk.
- [ ] The connection string uses TLS (Atlas `mongodb+srv://` does this by
      default).
- [ ] Backups are enabled or a manual backup plan exists.
- [ ] The production database does **not** contain the local demo accounts
      unless you intentionally migrated and secured them.

### First-time reference data

Reference data (departments, academic years, activity categories, UGC rules and
settings) is required. Run the production-safe seeder once from a one-off shell
on the backend host:

```powershell
flask --app wsgi seed-db --no-demo
```

- [ ] Reference data seeded with `--no-demo`.
- [ ] The seeder was **not** run with `--demo` in production.

### First administrator

There is no public admin sign-up. Create the first administrator from a one-off
shell. The command prompts for the email, name and a hidden password:

```powershell
flask --app wsgi create-admin
```

- [ ] First administrator created with a strong, unique password.
- [ ] The password is stored in a password manager, not in Git or chat.
- [ ] You can sign in as the administrator.
- [ ] Demo accounts are absent, disabled or have changed passwords.

If your host does not offer a shell, run these commands in a temporary job or
locally against the production `MONGODB_URI`, then remove the temporary
credentials.

---

## 5. Deploy the backend

These steps are platform-neutral. Use the equivalent settings on your host.

- [ ] Repository/branch selected.
- [ ] **Root directory:** `backend`.
- [ ] **Runtime:** Python 3.12.x (3.10+ supported; avoid untested major
      versions).
- [ ] **Build/install command:** `pip install -r requirements.txt`.
- [ ] **Start command:** use the included `Procfile`, or set:

  ```text
  gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60 --access-logfile - --error-logfile -
  ```

- [ ] **Health check path:** `/health`.
- [ ] Environment variables from Section 3 are set.
- [ ] The service listens on the host-provided `PORT`.
- [ ] The service is exposed publicly over HTTPS.
- [ ] The deploy logs show no secret values, stack traces or MongoDB credentials.
- [ ] `https://<BACKEND_DOMAIN>/health` returns HTTP 200.
- [ ] `https://<BACKEND_DOMAIN>/health/ready` returns HTTP 200 with MongoDB
      connected.
- [ ] The hosting platform reports the service as healthy.

### Notes about gunicorn

- `gunicorn` is a Linux/macOS production server. It is listed in
  `requirements.txt` and used by `Procfile`.
- Windows is for local development only; keep using `python run.py` there.
- `wsgi.py` defaults to the production configuration, so an unset `FLASK_ENV`
  does not silently start development mode.
- If your host injects a different port variable, adjust the bind command; do
  not hardcode port `5000` in production.

---

## 6. Deploy the frontend

### Build-time variables

| Variable | Required | Production value |
| --- | --- | --- |
| `VITE_API_BASE_URL` | Yes | `https://<BACKEND_DOMAIN>/api` |
| `VITE_USE_MOCK` | Yes | `false` |
| `VITE_APP_TITLE` | Optional | Your public title |
| `VITE_APP_SHORT_NAME` | Optional | Your short name |

- [ ] `VITE_API_BASE_URL` includes the `/api` suffix.
- [ ] `VITE_API_BASE_URL` uses the final public HTTPS backend domain.
- [ ] `VITE_USE_MOCK` is `false`.
- [ ] No secret is stored in any `VITE_*` variable.
- [ ] **Root directory:** repository root (where `package.json` lives).
- [ ] **Install command:** `npm ci` (or `npm install` if no lockfile is used).
- [ ] **Build command:** `npm run build`.
- [ ] **Output directory:** `dist`.
- [ ] Node.js 18+ is used (tested on Node 26).

### SPA routing / deep links

The React app uses `BrowserRouter`. The host must return `index.html` for client
routes such as `/login`, `/faculty/dashboard` and `/admin/users`; otherwise a
browser refresh returns 404.

Included in this repository:

- **Netlify:** [`public/_redirects`](public/_redirects) is copied into `dist/`
  and provides `/* /index.html 200`.
- **Vercel:** [`vercel.json`](vercel.json) rewrites all paths to `index.html`.

For other hosts:

- **Render Static Site:** add a rewrite rule with source `/*`, destination
  `/index.html`, action `Rewrite`.
- **Nginx:** add:

  ```nginx
  location / {
      try_files $uri $uri/ /index.html;
  }
  ```

- **Apache:** add a `.htaccess` in the document root:

  ```apache
  RewriteEngine On
  RewriteCond %{REQUEST_FILENAME} !-f
  RewriteCond %{REQUEST_FILENAME} !-d
  RewriteRule ^ /index.html [L]
  ```

- **GitHub Pages:** project sites are served under a subpath; set Vite's `base`
  and use a 404-based SPA workaround. A custom domain at the root is simpler.

- [ ] The chosen host has an SPA fallback rewrite.
- [ ] Refreshing `/login` returns the React app, not a 404.
- [ ] The landing page at `/` loads.
- [ ] HTTPS is active.

---

## 7. Post-deployment smoke tests

Run these only after both public URLs exist.

### Backend

- [ ] `GET https://<BACKEND_DOMAIN>/health` → HTTP 200 and the exact JSON.
- [ ] `GET https://<BACKEND_DOMAIN>/health/ready` → HTTP 200 when MongoDB is up.
- [ ] Wrong method (for example POST) returns HTTP 405, not a crash.
- [ ] A protected endpoint without a token returns HTTP 401.
- [ ] Login returns a token.
- [ ] Existing faculty/HOD/admin routes work.
- [ ] Score calculation and PDF download still work.
- [ ] Uploads persist after a redeploy/restart (persistent disk check).

### Frontend

- [ ] `GET https://<FRONTEND_DOMAIN>/` → HTTP 200.
- [ ] Landing page renders with no console errors.
- [ ] Login works for each role.
- [ ] Dashboard data loads from the public API (no connection error banner).
- [ ] Browser console shows no CORS error.
- [ ] Deep-link refresh works.
- [ ] Mobile layout still renders.
- [ ] `VITE_USE_MOCK` is false (no demo banner).

### Cross-origin checks

- [ ] `CORS_ORIGINS` exactly matches the frontend origin.
- [ ] Preflight `OPTIONS` to an API route succeeds.
- [ ] Cookies are not required (the app uses bearer tokens).
- [ ] No mixed-content warning (both sides HTTPS).

---

## 8. Activate UptimeRobot monitoring

Follow [`UPTIMEROBOT_SETUP.md`](UPTIMEROBOT_SETUP.md) in full.

- [ ] Monitor 1 created: `Faculty Profile Builder - Frontend`.
- [ ] Frontend URL: `https://<FRONTEND_DOMAIN>/`.
- [ ] Monitor 2 created: `Faculty Profile Builder - Backend`.
- [ ] Backend URL: `https://<BACKEND_DOMAIN>/health`.
- [ ] Both are HTTP(s), GET, 5-minute interval, expect HTTP 200.
- [ ] Alert email verified and attached to both monitors.
- [ ] Test notification received.
- [ ] Both monitors show **Up**.
- [ ] Activation date/time recorded: `________________`.

> Do not write "monitoring is active" until both monitors show **Up**.

---

## 9. Security hardening review

- [ ] `.env`, `.env.local`, uploads, build output, caches and virtual
      environments are ignored by Git.
- [ ] `git status` shows no secrets or generated artifacts.
- [ ] Production CORS is restricted to the real frontend origin.
- [ ] Demo accounts are not active in production.
- [ ] Demo password `Demo@123` is not valid anywhere public.
- [ ] `FLASK_DEBUG=false`; no debug tracebacks are visible.
- [ ] Backend error responses are generic JSON.
- [ ] Health endpoints reveal no database name, URI or credentials.
- [ ] MongoDB has authentication and network restrictions.
- [ ] HTTPS is enforced on both frontend and backend.
- [ ] The frontend bundle contains no secret (search the built `dist/` assets
      if unsure).
- [ ] Consider whether public `/api/docs` (endpoint list) and `/` (service
      metadata) should remain enabled; they expose route names but no secrets.
      Restrict them at the proxy if your institution requires it.
- [ ] Consider login rate limiting at the reverse proxy or host edge; it is not
      built into the application.
- [ ] Review host logs for suspicious requests after the first day.

---

## 10. After deployment — ongoing tasks

- [ ] Keep both UptimeRobot monitors active and review their history weekly.
- [ ] Confirm alert emails actually arrive when a test outage is safe to run.
- [ ] Enable database backups and test a restore before relying on them.
- [ ] Monitor disk usage for the persistent upload volume.
- [ ] Monitor MongoDB storage and connection counts.
- [ ] Review application and audit logs for failures or abuse.
- [ ] Renew TLS certificates automatically (most hosts do this).
- [ ] Apply dependency security updates on a schedule; re-run the full test
      suite afterward.
- [ ] Rotate `SECRET_KEY`/`JWT_SECRET_KEY` only with a planned re-login (all
      tokens become invalid).
- [ ] Review administrator accounts and remove unused ones.
- [ ] Update this checklist and the project report with real URLs and the
      monitoring activation date.
- [ ] Keep a rollback deployment ready.

---

## 11. Rollback plan

If a deployment is broken:

1. Keep the current environment variables and database intact.
2. Redeploy the last known-good commit on the host.
3. Verify `/health` and `/health/ready` first, then the frontend landing page.
4. Verify login and one protected API call.
5. If database data was changed by an incompatible migration, restore from the
   most recent backup.
6. Expect UptimeRobot to alert during the outage and recover automatically.
7. Record the incident and the root cause.

Do not delete the database as a first troubleshooting step.

---

## 12. Git review and commit commands

Review before committing. Do not push until you are satisfied.

```powershell
cd C:\facultyyyy
git status
git diff
git diff --stat
```

Check that no `.env`, uploads, `dist/`, `node_modules/`, caches or secrets are
staged:

```powershell
git status --ignored
```

Stage the intended files (adjust the list if your changes differ):

```powershell
git add UPTIMEROBOT_SETUP.md HEALTH_CHECK_DOCUMENTATION.md DEPLOYMENT_CHECKLIST.md
git add backend/app/routes/health_routes.py backend/app/routes/__init__.py
git add backend/app/__init__.py backend/app/config.py backend/app/cli.py
git add backend/tests/test_health.py backend/tests/test_cli.py
git add backend/wsgi.py backend/Procfile backend/requirements.txt
git add backend/.env.example backend/run.py
git add public/_redirects vercel.json
git add README.md backend/README.md docs/API_CONTRACT.md
```

Then commit and push explicitly:

```powershell
git commit -m "Add health monitoring endpoints and deployment readiness docs"
git push origin main
```

This repository may also contain earlier uncommitted feature work. Review
`git status` and include or separate those changes deliberately; never use
`git add .` without checking what it would include.

---

## 13. Sign-off

| Item | Done | Date | Notes |
| --- | :---: | --- | --- |
| Local tests pass | [ ] | | |
| Backend deployed | [ ] | | |
| Frontend deployed | [ ] | | |
| CORS verified | [ ] | | |
| Uploads persist | [ ] | | |
| First admin created | [ ] | | |
| `/health` returns 200 publicly | [ ] | | |
| `/health/ready` returns 200 publicly | [ ] | | |
| Frontend monitor shows Up | [ ] | | |
| Backend monitor shows Up | [ ] | | |
| Alert email verified | [ ] | | |

> Monitoring is **not active** until the last two monitor rows show **Up**.
