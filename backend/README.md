# Faculty Profile Builder — Flask + MongoDB Backend

A Flask REST API that stores faculty profiles, qualifications, teaching
experience, Category I/II/III activities, evidence documents and UGC 2018
Academic/Research Score calculations in MongoDB.

The React frontend in the repository root consumes this API. The HTTP contract
is documented in [`../docs/API_CONTRACT.md`](../docs/API_CONTRACT.md); the
scoring methodology is documented in
[`../docs/UGC_API_CALCULATION_METHODOLOGY.md`](../docs/UGC_API_CALCULATION_METHODOLOGY.md).

---

## 1. Stack

| Layer | Choice |
| --- | --- |
| Framework | Flask 3.0.3 (application factory) |
| Database | MongoDB via PyMongo / Flask-PyMongo-compatible helpers |
| Authentication | Flask-JWT-Extended bearer tokens with a MongoDB token blocklist |
| Authorisation | Role guards for `faculty`, `hod` and `admin` |
| File handling | Server-side extension, magic-byte, size and content validation |
| Reports | ReportLab PDF generation server-side |
| CORS | Flask-CORS |
| Tests | pytest (real local MongoDB, or mongomock with `MONGO_MOCK=1`) |

MongoDB is the only supported application database. There are no SQLAlchemy
models, SQL migrations, MySQL/PostgreSQL/SQLite settings or Alembic commands.

---

## 2. Directory structure

```
backend/
├── app/
│   ├── db.py                    # Mongo client, database access, indexes
│   ├── config.py                # Environment-driven configuration
│   ├── cli.py                   # create-admin operational command
│   ├── extensions.py            # JWT and CORS instances
│   ├── errors.py                # ApiError / ValidationError / 403 / 404 / 409
│   ├── serializers.py           # Canonical JSON consumed by React
│   ├── routes/
│   │   ├── auth_routes.py
│   │   ├── faculty_routes.py
│   │   ├── activity_routes.py
│   │   ├── document_routes.py
│   │   ├── score_routes.py
│   │   ├── hod_routes.py
│   │   ├── admin_routes.py
│   │   ├── report_routes.py
│   │   ├── notification_routes.py
│   │   ├── reference_routes.py
│   │   └── health_routes.py     # Public liveness and database readiness
│   ├── services/
│   │   ├── ugc_rules.py         # Verified UGC 2018 Table 2 catalogue
│   │   ├── ugc_calculator.py    # Pure scoring engine
│   │   ├── calculation_service.py
│   │   ├── activity_service.py
│   │   ├── document_service.py  # Shared document filters/verification
│   │   └── reports.py
│   └── utils/                   # Auth, helpers, files, audit, responses
├── tests/                       # pytest suites
├── uploads/                     # Local evidence storage (git-ignored)
├── requirements.txt
├── run.py
├── wsgi.py                      # Production entry point (gunicorn)
├── Procfile                     # gunicorn start command for PaaS hosts
├── seed.py
├── pytest.ini
└── .env.example
```

---

## 3. Local setup

### 3.1 Prerequisites

- Python 3.10+ (developed with 3.12)
- MongoDB running locally, or a MongoDB Atlas connection string
- Node.js for the React frontend (see the root README)

### 3.2 Install

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 3.3 Configure

```bash
cp .env.example .env
```

At minimum set `MONGODB_URI`, `MONGODB_DB`, `SECRET_KEY` and
`JWT_SECRET_KEY`. The default local URI is
`mongodb://127.0.0.1:27017`. **Never commit the real `.env`.**

### 3.4 Seed and run

```bash
python -m flask --app run.py seed-db
python run.py
```

The API runs at `http://127.0.0.1:5000`, with health and docs endpoints:

- `GET /` — service metadata
- `GET /health` — public, lightweight liveness check (no MongoDB call)
- `GET /health/ready` — public MongoDB readiness check (`503` if disconnected)
- `GET /api/docs` — generated endpoint list

Development startup also seeds automatically when the database is empty
(`AUTO_SEED=true`). In production, automatic seeding is disabled; run
`flask --app wsgi seed-db --no-demo` once for reference data and
`flask --app wsgi create-admin` for the first administrator.

### 3.5 Demo accounts

Password for all demo accounts: `Demo@123`.

| Role | Email | Employee ID |
| --- | --- | --- |
| Administrator | `admin@college.edu` | `ADM001` |
| HOD (CSE) | `hod@college.edu` | `FAC100` |
| Faculty (CSE) | `faculty@college.edu` | `FAC101` |
| Faculty (CSE) | `faculty2@college.edu` | `FAC102` |
| Faculty (ECE) | `faculty3@college.edu` | `FAC103` |

Change demo passwords immediately outside a local environment.

---

## 4. MongoDB configuration

```env
MONGODB_URI=mongodb://127.0.0.1:27017
MONGODB_DB=faculty_profile_builder
MONGODB_CONNECT_TIMEOUT_MS=5000
```

For Atlas use a `mongodb+srv://...` URI and allow the server IP. Indexes for
users, activities, documents, calculations, audit logs, notifications and
tokens are created at startup in `app/db.py`. BSON ObjectIds are serialised to
JSON strings; the frontend treats IDs as opaque strings.

The test suite uses `MONGODB_TEST_DB` (default
`faculty_profile_builder_test`) and drops/reseeds it for each test. Set
`MONGO_MOCK=1` to run the same suite against mongomock without a MongoDB
server.

---

## 5. Roles and workflows

### Faculty

- Profile, qualifications and teaching experience CRUD.
- Category I (teaching), Category II (co-curricular/professional development)
  and Category III (research) activities.
- Draft → Pending submission; revision of Draft/Rejected items.
- Evidence upload and authenticated download.
- Official/provisional UGC score preview, calculation history and PDF reports.

### HOD

- Department summary and faculty directory.
- Activity verification queue; approve or reject pending activities.
- Department evidence queue; verify or reject supporting documents with the same
  rules that administrators use.
- Rejection requires remarks for activities and documents.
- Department faculty scores and department reports/PDFs.
- Cross-department access is rejected with `403`.

### Administrator

- Users, roles, departments, academic years and a single active year.
- Verified UGC scoring-rule catalogue (versioned).
- Activity categories and optional institutional category caps.
- Institution-wide document verification queue.
- Settings (including the active advisory eligibility profile), audit logs and
  institution-wide reports.
- Administrators can calculate scores for any faculty member and may override
  the active eligibility profile for a single calculation.

State rules enforced by the API:

- New activities are `Draft` or `Pending`.
- Only `Draft` and `Rejected` activities can be edited, deleted or submitted.
- Only `Pending` activities can be approved or rejected.
- Approved activities cannot be modified by faculty.
- Rejected activities can be revised and resubmitted.

---

## 6. UGC 2018 Academic/Research Score

The backend implements the UGC 2018 Appendix II Table 2 framework as
`ugc-2018-ars` with the versioned rule catalogue `UGC-2018-ARS-v1.0`.

- 37 verified Table 2 rules across items 1–6.
- Impact-factor augmentation for research papers using the official tiers.
- Author shares, project PI/Co-PI shares and joint-supervision shares.
- Combined 30% cap on items 5(b) and 6.
- Minimum three-of-six categories warning.
- Optional institutional category caps (`max_score_limit`, null by default).
- `VERIFIED_ONLY` official calculations and `ALL_ACTIVITIES` provisional
  previews.
- Official calculations require HOD approval and, by default, verified evidence.
- Eligibility profiles are advisory; no threshold is invented where the
  regulation does not prescribe one.
- 2023 and 2024 amendments were reviewed and do not change Table 2 point values.

Full methodology, source references and limitations:
[`../docs/UGC_API_CALCULATION_METHODOLOGY.md`](../docs/UGC_API_CALCULATION_METHODOLOGY.md).

Score endpoints:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/scores` | Latest official score or provisional preview |
| `GET` | `/api/scores/category/{key}` | `cat1`, `cat2` or `cat3` |
| `POST` | `/api/scores/calculate` | Persist a calculation |
| `GET` | `/api/scores/history` | Calculation history (role-scoped) |
| `GET` | `/api/scores/history/{id}` | Full breakdown |

`POST /api/scores/calculate` accepts `facultyId` from HODs/admins and a
`profileId` override from administrators only. History requests are limited to
the caller's own records or, for HODs, faculty in their department.

Reports are generated server-side and never calculated by the browser.

---

## 7. Evidence uploads

- Allowed types: PDF, JPG, JPEG, PNG.
- Maximum size: `MAX_CONTENT_LENGTH` (default 16 MB; settings default 10 MB).
- Validation checks extension, magic bytes, non-empty content and size.
- Stored filenames are random; the original name, MIME type, size and SHA-256
  checksum are stored in MongoDB.
- Files are stored under `UPLOAD_FOLDER/<faculty_id>/` outside the web root.
- Downloads require a bearer token. Owners, the department HOD and
  administrators may download; other users receive `403`.
- Verification status: `Pending`, `Verified` or `Rejected`.
- Uploads may include an optional `activityId` so the evidence is attached to a
  specific activity and can satisfy official-score evidence gating.
- HODs verify department evidence with `GET/PUT /api/hod/documents…`;
  administrators use `GET/PUT /api/admin/documents…`. Rejection requires
  remarks, and every decision notifies the owner and writes an audit entry.

---

## 8. Testing

Run the full suite from `backend/`:

```bash
python -m pytest
```

The suite covers:

- Health/liveness and database readiness endpoints, including failure behavior.
- The production-safe `create-admin` command.
- Authentication, registration, password reset and token revocation.
- Faculty profile, qualification and experience CRUD.
- Activity creation, filtering, state transitions and ownership.
- HOD activity verification and cross-department guards.
- Document upload/download/delete, type validation, access control, activity
  linking, and HOD/admin verification queues (including cross-department and
  rejection-remarks cases).
- UGC calculator unit tests: rules, impact factor, shares, caps, evidence
  gating, eligibility and category limits.
- Score calculation/history (including HOD department scoping and the admin
  eligibility-profile override) and PDF reports.
- Admin user/reference/settings/report flows.
- Role guards, missing/invalid/expired tokens and password-hash leakage.

Tests use the local MongoDB test database when reachable and fall back to
mongomock:

```bash
# Force mongomock
MONGO_MOCK=1 python -m pytest

# Use a specific test database
MONGODB_TEST_DB=faculty_profile_builder_test python -m pytest
```

---

## 9. Production deployment

- Set `FLASK_ENV=production`.
- Set long random `SECRET_KEY` and `JWT_SECRET_KEY` values. Startup intentionally
  fails if they are missing, weak or still the development defaults.
- Set `CORS_ORIGINS` to the exact public frontend origin(s); production fails
  closed when the list is empty.
- Set `AUTO_SEED=false` (production ignores it anyway) and `FLASK_DEBUG=false`.
- Point `UPLOAD_FOLDER` at persistent storage; container-local files are lost on
  redeploy.
- Run gunicorn from the `backend/` directory with the included `Procfile`:

  ```text
  gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60
  ```

- Use the platform health-check path `/health`.
- Seed reference data once with `flask --app wsgi seed-db --no-demo`, then create
  the first administrator with `flask --app wsgi create-admin`.
- Never run `seed-db --demo` in production: it creates accounts with the public
  demo password.

Full instructions: [`../DEPLOYMENT_CHECKLIST.md`](../DEPLOYMENT_CHECKLIST.md) and
[`../UPTIMEROBOT_SETUP.md`](../UPTIMEROBOT_SETUP.md).

---

## 10. Security notes

- All protected routes require a valid JWT and enforce roles server-side.
- Logout writes the token identifier to the `token_blocklist` collection.
- Deactivating a user invalidates existing tokens.
- Password hashes are never serialised.
- Uploads are validated server-side and served only through authenticated
  routes.
- Set long random `SECRET_KEY` and `JWT_SECRET_KEY` values in production.
- Set `AUTO_SEED=false` and `FLASK_DEBUG=false` in production.
- Never run the seeder with `--demo` on a public deployment.
- Serve the API over HTTPS and restrict `CORS_ORIGINS` to trusted origins.
- MongoDB should require authentication and network restrictions in production.
- Health endpoints are public by design and must never expose secrets or
  database details.

---

## 11. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Startup fails connecting to MongoDB | MongoDB not running or wrong URI | Start MongoDB; check `MONGODB_URI` |
| `401` immediately after login | Token expired or account deactivated | Sign in again; check user status |
| `403` on a score or report | Role/department mismatch | Use the correct role or target faculty |
| Upload rejected | Extension, MIME magic bytes or size | Use PDF/JPG/PNG under the size limit |
| Empty score | No activities for the active year | Add activities or select another year |
| Official score lower than preview | Pending/unverified items are excluded | Verify activities and evidence |
| Seed command duplicates nothing | Seeder is idempotent | Use it to refresh reference data |
