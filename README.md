# Faculty Profile Builder with Automated API Calculation System

A full-stack, role-based academic dashboard for faculty, Heads of Department
(HOD) and administrators. Faculty build their profile and submit teaching,
co-curricular and research activities; HODs verify them; administrators manage
users, departments, academic years and scoring configuration. The Flask backend
calculates the UGC 2018 Academic/Research Score (Appendix II, Table 2) and
generates PDF reports. MongoDB is the only application database.

This repository contains both the **React frontend** (`src/`) and the **Flask
REST backend** (`backend/`). The frontend can also run against an opt-in
in-browser mock backend for UI review.

---

## Contents

- [Tech stack](#tech-stack)
- [Features by role](#features-by-role)
- [Quick start](#quick-start)
- [Environment variables](#environment-variables)
- [Backend and API contract](#backend-and-api-contract)
- [Demo mode](#demo-mode)
- [Available scripts](#available-scripts)
- [Project structure](#project-structure)
- [Route map](#route-map)
- [Authentication and sessions](#authentication-and-sessions)
- [Design system](#design-system)
- [API contract](#api-contract)
- [Health checks and monitoring](#health-checks-and-monitoring)
- [Testing](#testing)
- [Security notes](#security-notes)
- [Known limitations](#known-limitations)
- [Troubleshooting](#troubleshooting)

---

## Tech stack

| Layer | Choice |
| --- | --- |
| UI | React 18 (function components and hooks) |
| Language | JavaScript (JSX), no TypeScript |
| Routing | React Router 6 |
| Styling | Plain CSS files only, no CSS framework, no inline styles |
| HTTP | Fetch API via one centralised client |
| Build tool | Vite 5 |
| Icons | Inline SVG through a local `Icon` component |
| Backend | Python Flask 3 REST API (application factory) |
| Database | MongoDB (PyMongo); no MySQL/SQLite/PostgreSQL |
| Authentication | Flask-JWT-Extended bearer tokens + MongoDB blocklist |
| Reports | ReportLab server-side PDF generation |

No Bootstrap, Tailwind, Material UI, Ant Design, jQuery, Next.js, chart library
or AI/chatbot integration is used.

---

## Features by role

### Faculty

- Dashboard with profile completeness, activity statistics and the
  backend-calculated UGC Academic/Research Score (with empty states when no
  score exists).
- Personal profile editing; educational qualifications and work experience CRUD.
- Category I (teaching), Category II (co-curricular/professional development) and
  Category III (research) activity forms with draft/save-and-submit workflows.
- Unified activity list with search, category, academic-year and status filters.
- Edit, delete and submit only for `Draft` and `Rejected` activities.
- Supporting document vault with server-provided upload limits, authenticated
  downloads and drag-and-drop upload. Evidence can be linked to an activity so
  verified documents count toward the official score.
- Official/provisional UGC score screen with category-wise breakdown, rule
  codes, caps, eligibility checks, warnings and calculation history — display
  only; the browser never recomputes scores.
- Category III forms capture optional UGC classification metadata (publication
  type, author count, patent scope, project amount/status/role, guidance degree
  and status, conference level) so the correct Table 2 row is unambiguous.
- Reports: preview and server-generated PDF download.
- Notifications and password change.

### HOD

- Department dashboard: faculty count, submissions, pending verification,
  approval/rejection totals and per-faculty score overview.
- Department faculty directory and full profile modal (qualifications,
  experience, completion, activities, score).
- Activity verification queues: all, pending, approved and rejected.
- Approve/reject with mandatory remarks on rejection; supporting document
  download; only `Pending`/`Submitted` items can be decided.
- Department evidence queue: search and filter supporting documents, verify or
  reject uploaded documents, and only see evidence from the HOD's department.
- Department report preview and PDF download.

### Administrator

- System metrics and recent activity summary.
- User management: create/edit accounts, assign roles and departments,
  activate/deactivate (cannot deactivate your own account).
- Faculty overview (read-only) with activity and score totals.
- Department management, academic-year management with a single active year.
- UGC 2018 Table 2 scoring-rule catalogue (read-only verified values) with
  institutional per-activity maximum/version overrides.
- Institution-wide evidence queue with the same document search, filtering and
  verification workflow as the HOD queue.
- Activity category management (keys and activity types).
- Audit log viewer with search and action filters.
- System settings: institution details, registration policy, rejection-remarks
  policy, upload constraints and the active advisory eligibility profile.
- Institution-wide report preview and PDF download.

### Shared

- Public landing page at `/` for signed-out visitors; authenticated users are
  sent to their role dashboard.
- Login, registration, forgot password, reset password, change password.
- Role-aware sidebar and navbar, protected routes, `403` and `404` pages.
- Global 401 handling that signs the user out once.
- Responsive layouts for desktop, tablet and mobile.
- Accessible labels, focus states, keyboard-friendly modals and status badges.

---

## Quick start

### Prerequisites

- Node.js 18 or newer (developed on Node 26)
- npm 9 or newer
- Python 3.10+ (developed with 3.12)
- MongoDB running locally (`mongodb://127.0.0.1:27017`) or a MongoDB Atlas URI

### 1. Start the backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
python -m flask --app run.py seed-db
python run.py
```

The API runs at `http://127.0.0.1:5000`. See
[`backend/README.md`](backend/README.md) for MongoDB, seeding and environment
details.

### 2. Start the frontend

```bash
npm install
cp .env.example .env        # Windows: copy .env.example .env
npm run dev
```

Vite starts on `http://localhost:3000` (configured in `vite.config.js`). Set
`VITE_API_BASE_URL=http://localhost:5000/api` in the frontend `.env`.

### 3. Sign in

Real backend demo accounts use the password `Demo@123`:

| Role | Email |
| --- | --- |
| Faculty | `faculty@college.edu` |
| HOD | `hod@college.edu` |
| Administrator | `admin@college.edu` |

### Production build

```bash
npm run build
npm run preview
```

The static output is written to `dist/`. Serve it from any static host or from
Flask. If the frontend and API are on different origins, configure CORS on the
backend; if they share an origin, set `VITE_API_BASE_URL=/api`.

For deployment and monitoring preparation, see
[`DEPLOYMENT_CHECKLIST.md`](DEPLOYMENT_CHECKLIST.md),
[`UPTIMEROBOT_SETUP.md`](UPTIMEROBOT_SETUP.md) and
[`HEALTH_CHECK_DOCUMENTATION.md`](HEALTH_CHECK_DOCUMENTATION.md). No public
deployment or active monitor is assumed by this repository.

---

## Environment variables

Vite only exposes variables prefixed with `VITE_`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `http://localhost:5000/api` in `.env.example`; `/api` if unset | Base URL prepended to every API path |
| `VITE_APP_TITLE` | — | Application title metadata |
| `VITE_APP_SHORT_NAME` | — | Short application name |
| `VITE_USE_MOCK` | `false` | Enables the in-browser demo backend |

Example `.env`:

```env
VITE_API_BASE_URL=http://localhost:5000/api
VITE_APP_TITLE=Faculty Profile Builder with Automated API Calculation System
VITE_APP_SHORT_NAME=Faculty Profile
VITE_USE_MOCK=false
```

> `.env` is for local development. For a production build, set the same
> variables in the build environment. Never ship `VITE_USE_MOCK=true`.

---

## Backend and API contract

The bundled Flask backend lives in [`backend/`](backend/README.md) and uses
MongoDB. It implements:

- JWT authentication with role guards and token revocation.
- Faculty profile, qualification and experience CRUD.
- Category I/II/III activities with HOD verification.
- Evidence upload/download with validation, activity linking, and
  department-scoped HOD or institution-wide administrator verification queues.
- The UGC 2018 Academic/Research Score engine, calculation history and PDF
  reports.
- Administrator user, department, academic-year, rule, category, eligibility
  profile and settings management.

The frontend expects the routes, payloads, status codes and error format in
[`docs/API_CONTRACT.md`](docs/API_CONTRACT.md). The scoring rules, caps,
author shares, evidence gating and eligibility profiles are documented in
[`docs/UGC_API_CALCULATION_METHODOLOGY.md`](docs/UGC_API_CALCULATION_METHODOLOGY.md).

No endpoint is invented at runtime: every call lives in `src/api/`.

If the backend is unreachable, the UI shows a clear connection error
(`ApiError` with `status: 0`) instead of falling back to fake data.

---

## Demo mode

Demo mode exists so the interface can be reviewed without Flask. It is strictly
opt-in:

```env
VITE_USE_MOCK=true
```

Restart `npm run dev`. A visible “Demo data” banner appears, and the login screen
lists the demo accounts:

| Role | Email | Password |
| --- | --- | --- |
| Faculty | `faculty@college.edu` | `Demo@123` |
| HOD | `hod@college.edu` | `Demo@123` |
| Admin | `admin@college.edu` | `Demo@123` |

Demo state is persisted in `localStorage` under `fps_demo_backend_v1`. To reset
it, clear that key in DevTools (or call `resetMockBackend()` from
`src/api/mock/mockAdapter.js`). The mock adapter is loaded lazily, so its dataset
is not part of the normal request path.

When `VITE_USE_MOCK` is `false`, the mock code is never called and real network
errors are surfaced to the user.

---

## Available scripts

| Command | Description |
| --- | --- |
| `npm run dev` | Start the Vite dev server with hot reload |
| `npm run build` | Create a production bundle in `dist/` |
| `npm run preview` | Serve the production bundle locally |
| `npm run test:ui` | Headless route/render/responsive smoke test (requires a running dev server with demo mode) |
| `npm run test:flows` | Headless interaction test: faculty create/submit, HOD approve, admin create user (demo mode) |

The two test scripts use `puppeteer-core` and an installed Chrome at
`C:\Program Files\Google\Chrome\Application\chrome.exe` by default. Pass a
different base URL as the first argument:

```bash
node scripts/ui-smoke.mjs http://localhost:3000
node scripts/ui-flows.mjs http://localhost:3000
```

They are development aids and are not part of the production bundle.

---

## Project structure

```
faculty-profile/
├── backend/
│   ├── app/                    # Flask routes, services, serializers, utils
│   ├── tests/                  # pytest suites (including health checks)
│   ├── seed.py                 # MongoDB reference data + optional demo accounts
│   ├── run.py                  # Local development entry point
│   ├── wsgi.py                 # Production entry point (gunicorn)
│   ├── Procfile                # PaaS start command
│   ├── requirements.txt
│   └── README.md
├── docs/
│   ├── API_CONTRACT.md         # Frontend/backend contract
│   └── UGC_API_CALCULATION_METHODOLOGY.md
├── index.html                  # Vite entry (root level)
├── public/
│   ├── favicon.svg
│   └── _redirects              # Netlify SPA fallback
├── scripts/
│   ├── ui-smoke.mjs            # Route/render/mobile smoke test
│   └── ui-flows.mjs            # Interaction flow test
├── src/
│   ├── api/
│   │   ├── apiClient.js        # Fetch wrapper, token, 401 event, blobs
│   │   ├── authApi.js
│   │   ├── facultyApi.js
│   │   ├── activityApi.js
│   │   ├── documentApi.js
│   │   ├── scoreApi.js
│   │   ├── hodApi.js
│   │   ├── adminApi.js
│   │   ├── reportApi.js
│   │   ├── notificationApi.js
│   │   ├── systemApi.js
│   │   └── mock/
│   │       ├── demoData.js     # Demo dataset (opt-in only)
│   │       └── mockAdapter.js  # Demo route table
│   ├── components/             # Layout, Sidebar, Navbar, Modal, guards, ...
│   ├── context/AuthContext.jsx
│   ├── hooks/                  # useAuth, useReferenceData
│   ├── pages/                  # One component per screen
│   ├── styles/                 # global, auth, dashboard, forms, tables, ...
│   ├── utils/helpers.js
│   ├── App.jsx                 # Route map and role guards
│   └── main.jsx                # Entry, CSS imports, providers
├── vercel.json                 # Vercel SPA fallback
├── UPTIMEROBOT_SETUP.md        # Monitor setup guide
├── HEALTH_CHECK_DOCUMENTATION.md
├── DEPLOYMENT_CHECKLIST.md
└── vite.config.js
```

---

## Route map

### Public

| Path | Screen |
| --- | --- |
| `/` | Public landing page (signed-out) or role redirect |
| `/login` | Sign in |
| `/register` | Faculty self-registration |
| `/forgot-password` | Request reset link |
| `/reset-password?token=…` | Set a new password |

### Faculty (`role = faculty`)

`/faculty/dashboard`, `/faculty/profile`, `/faculty/qualifications`,
`/faculty/experience`, `/faculty/activities`, `/faculty/category-1`,
`/faculty/category-2`, `/faculty/category-3`, `/faculty/documents`,
`/faculty/api-score`, `/faculty/reports`, `/faculty/notifications`,
`/faculty/change-password`.

### HOD (`role = hod`)

`/hod/dashboard`, `/hod/faculty-members`, `/hod/faculty-profiles`,
`/hod/verification`, `/hod/documents`, `/hod/pending-approvals`,
`/hod/approved-activities`, `/hod/rejected-activities`, `/hod/reports`,
`/hod/notifications`.

### Admin (`role = admin`)

`/admin/dashboard`, `/admin/users`, `/admin/faculty`, `/admin/documents`,
`/admin/departments`, `/admin/academic-years`, `/admin/scoring-rules`,
`/admin/categories`, `/admin/reports`, `/admin/audit-logs`, `/admin/settings`,
`/admin/notifications`.

Unauthenticated users are redirected to `/login` from protected routes; signed
out visitors see the public landing page at `/`. Authenticated users who open a
route outside their role see `/403`. `/` and `/dashboard` redirect authenticated
users to the correct role home.

---

## Authentication and sessions

- `POST /auth/login` returns `{ token, user }`. The token is treated as opaque.
- “Remember me” stores the token and user in `localStorage`; otherwise they go to
  `sessionStorage`. The unused storage is cleared on each login.
- On load, an existing token is re-validated with `GET /auth/me`.
- Any `401` clears the token and emits a single global `fps:unauthorized` event;
  `AuthContext` responds by signing out. The user returns to `/login`.
- Logout calls `POST /auth/logout` but always clears local state.
- Roles are never hardcoded into the UI as permissions; the backend must enforce
  them on every route. The frontend only hides navigation and routes.

---

## Design system

- Navy-blue and white academic dashboard theme defined as CSS custom properties
  in `src/styles/global.css`.
- All styling lives in separate CSS files imported once in `src/main.jsx`.
  Components contain no inline style attributes except dynamic progress widths
  (for example score bars), which cannot be expressed in a static stylesheet.
- Shared primitives: cards, tables, stat cards, form controls, alerts, badges,
  modals, empty states and a timeline.
- Responsive breakpoints in `src/styles/responsive.css` cover desktop, tablet
  and mobile. Tables become horizontally scrollable rather than breaking the
  page; the sidebar collapses to a drawer on small screens.

---

## API contract

See [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md) for:

- Base URL, headers, encoding and CORS.
- Token and role rules.
- Every endpoint with request/response examples.
- Status codes and error semantics.
- Activity state-transition rules.
- Score, report, notification and reference-data shapes.
- The demo-mode contract.

See [`docs/UGC_API_CALCULATION_METHODOLOGY.md`](docs/UGC_API_CALCULATION_METHODOLOGY.md)
for the verified UGC 2018 Table 2 rules, author/project shares, caps,
official-vs-provisional calculation, eligibility profiles, amendment review and
limitations.

The mock adapter mirrors the contract so screens behave the same way against the
real backend.

---

## Health checks and monitoring

The Flask backend has two unauthenticated endpoints for operations:

| Endpoint | Purpose | Expected success |
| --- | --- | --- |
| `GET /health` | Lightweight liveness check for UptimeRobot; does not touch MongoDB | `200` `{"status":"healthy","service":"Faculty Profile Builder API"}` |
| `GET /health/ready` | Separate MongoDB readiness check | `200` when connected, `503` when not |

The deployed system is designed for two independent UptimeRobot HTTP(s)
monitors: the public React URL and the Flask `/health` URL, every 5 minutes,
expecting HTTP 200. Public URLs are placeholders until deployment; monitoring
is **not active** yet. See [`HEALTH_CHECK_DOCUMENTATION.md`](HEALTH_CHECK_DOCUMENTATION.md)
and [`UPTIMEROBOT_SETUP.md`](UPTIMEROBOT_SETUP.md).

Production uses `backend/wsgi.py` with gunicorn (`backend/Procfile`).
`ProductionConfig` disables automatic demo seeding, fails closed on CORS, and
requires strong `SECRET_KEY`/`JWT_SECRET_KEY` values. Create the first
administrator with `flask --app wsgi create-admin`; see
[`DEPLOYMENT_CHECKLIST.md`](DEPLOYMENT_CHECKLIST.md).

---

## Testing

### Backend

```bash
cd backend
python -m pytest          # 77 tests; uses local MongoDB or MONGO_MOCK=1
```

The backend suite covers authentication, profile CRUD, activities, HOD
verification, document verification queues, the UGC calculator, scores/history
scoping, reports, admin routes, role guards, token handling, health/readiness
probes and the production-safe `create-admin` command.

### Frontend

```bash
npm run build                 # production build must succeed
npm run test:ui               # all faculty/HOD/admin routes, console errors, mobile overflow
npm run test:flows            # create/submit/approve/create-user interaction paths
```

The smoke tests check:

- The signed-out landing page at `/`.
- Login for all three roles.
- Every role route (including both document-verification queues) renders the
  layout, contains content and shows no error banner or console error.
- No horizontal page overflow at 1440 px or 390 px.
- Faculty can create a draft and submit it.
- HOD can approve a pending activity with remarks.
- HOD and admin can verify pending evidence documents.
- Admin can create a user account.

Run them against demo mode (`VITE_USE_MOCK=true`) with the dev server running.
They are not a substitute for integration testing against the real Flask API.

---

## Security notes

- Never commit `.env` files containing secrets.
- The backend must validate every request; the frontend’s checks are for UX only.
- Store JWTs securely for your deployment model. This app uses browser storage
  because the backend issues bearer tokens; if you adopt cookies, update
  `apiClient.js` accordingly.
- Serve over HTTPS in production.
- Uploaded files must be validated server-side and served only through
  authenticated download routes.
- Do not enable demo mode in production.

---

## Known limitations

- MongoDB must be running (locally or Atlas); the backend does not fall back to
  another database.
- Score values require activities and HOD verification; an empty year shows an
  empty state instead of a fabricated score.
- Profile completeness is a local UI indicator derived from filled fields and
  section presence; it is not an official API score.
- There is no pagination because the contract returns full arrays. Add it in the
  API modules and tables if dataset size requires it.
- Reports are generated by the backend; the frontend only previews returned JSON
  and downloads returned bytes.
- The UGC calculator is an aid for CAS/recruitment review, not a substitute for
  the screening/selection committee's decision.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| “Unable to reach the server at …” | Flask not running or wrong base URL | Start Flask; check `VITE_API_BASE_URL` |
| Backend exits on startup | MongoDB not running or wrong URI | Start MongoDB; check `MONGODB_URI` |
| CORS error in the console | Backend does not allow the Vite origin/headers | Configure Flask-CORS as shown in the API contract |
| Immediate redirect to `/login` | Token expired or `/auth/me` returned 401 | Sign in again; check token lifetime |
| Login succeeds but dashboard is empty | Backend returned no data for that user | Verify seed data and role/department links |
| File upload rejected before sending | File type/size outside `/config/upload` | Adjust server config or choose another file |
| PDF download does nothing | Endpoint returned JSON instead of bytes | Return the file with the correct `Content-Type` |
| Demo mode not active | `VITE_USE_MOCK` set after the server started | Restart `npm run dev` |
| Port 3000 already in use | Another process owns the port | Stop it or run `npm run dev -- --port 5173` |
