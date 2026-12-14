# Faculty Profile Builder — Implementation Overview

This document describes how the bundled Flask backend is organised. The
application is built with **Python, Flask and MongoDB** only. Scores are
produced by the deterministic UGC 2018 Academic/Research Score engine; no
AI/ML component evaluates or adjusts a faculty member's score.

For setup instructions see [`README.md`](../README.md). For the scoring rules
see [`docs/UGC_API_CALCULATION_METHODOLOGY.md`](../docs/UGC_API_CALCULATION_METHODOLOGY.md).
For request/response shapes see [`docs/API_CONTRACT.md`](../docs/API_CONTRACT.md).

---

## Architecture at a glance

| Layer | Modules | Responsibility |
| --- | --- | --- |
| Application factory | `app/__init__.py`, `app/config.py` | Build the Flask app, load configuration, register blueprints, JWT callbacks, CORS, error handlers and the `/health` check. |
| Persistence | `app/db.py` | Single PyMongo client, connection helpers and index creation. |
| Routes | `app/routes/*.py` | Auth, faculty, activities, documents, scores, HOD, admin, reports, notifications and shared reference data. |
| Services | `app/services/*.py` | UGC rule catalogue, calculator, calculation persistence, activity mapping and PDF generation. |
| Serialisation | `app/serializers.py` | Convert BSON documents into the JSON shapes consumed by the React client. |
| Utilities | `app/utils/*.py` | Auth/role guards, validation helpers, secure file handling, audit logging and response envelopes. |
| Seed data | `seed.py` | Departments, academic years, categories, settings, UGC rules, demo users, activities and evidence files. |
| Tests | `tests/*.py` | Pytest suite covering auth, profiles, activities, documents, scores, calculation rules, HOD/admin flows and security. |

---

## Execution phases (current implementation)

| Phase | Milestone | Key modules | Status |
| :---: | :--- | :--- | :---: |
| 1 | App factory, configuration, health check | `app/__init__.py`, `app/config.py` | Complete |
| 2 | MongoDB connection, indexes and seed data | `app/db.py`, `seed.py` | Complete |
| 3 | JWT authentication, roles and token blocklist | `app/routes/auth_routes.py`, `app/utils/auth.py` | Complete |
| 4 | Faculty profile, qualifications and experience | `app/routes/faculty_routes.py` | Complete |
| 5 | Category I/II/III activity lifecycle | `app/routes/activity_routes.py`, `app/services/activity_service.py` | Complete |
| 6 | Evidence upload, validation and secure storage | `app/routes/document_routes.py`, `app/utils/file_handler.py` | Complete |
| 7 | HOD verification and administrative management | `app/routes/hod_routes.py`, `app/routes/admin_routes.py` | Complete |
| 8 | UGC 2018 Academic/Research Score engine | `app/services/ugc_rules.py`, `app/services/ugc_calculator.py`, `app/services/calculation_service.py` | Complete |
| 9 | PDF reports and previews | `app/services/reports.py`, `app/routes/report_routes.py` | Complete |
| 10 | Automated tests and API documentation | `tests/*`, `docs/API_CONTRACT.md` | Complete |
| 11 | MongoDB deployment and local verification | `README.md`, `backend/.env.example` | Complete |

---

## Core principles

1. **Deterministic scoring.** Every point value comes from the versioned UGC
   2018 Table 2 catalogue. Official (`VERIFIED_ONLY`) calculations only award
   points to HOD-approved activities with verified evidence; provisional
   (`ALL_ACTIVITIES`) previews include draft and pending items.
2. **Single database.** MongoDB is the only application database. There are no
   SQLAlchemy models, migrations or SQL databases.
3. **ObjectId handling.** MongoDB `ObjectId` values are serialised as JSON
   strings, and the React client tolerates string identifiers.
4. **Role-based access.** `faculty`, `hod` and `admin` roles are enforced on
   every protected route; HOD access is scoped to the caller's department.
5. **Secure evidence.** Uploads are checked by extension and binary signature,
   stored under UUID filenames, hashed with SHA-256 and only served through
   authenticated download endpoints.
6. **Transparent reporting.** Every calculation stores its rule version,
   framework, category breakdown, caps, eligibility checks and warnings so a
   result can be reproduced and audited later.
