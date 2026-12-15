# Health Check Documentation

> **Status:** implemented and tested locally. This document does not mean the
> project is deployed or that UptimeRobot is active. Public URLs do not exist
> yet; use the placeholders in [`UPTIMEROBOT_SETUP.md`](UPTIMEROBOT_SETUP.md).

---

## 1. Summary

The Flask backend exposes two public, unauthenticated endpoints:

| Method | Path | Checks MongoDB? | Success | Failure |
| --- | --- | --- | --- | --- |
| `GET` | `/health` | No | `200` | — (always 200 while Flask is running) |
| `GET` | `/health/ready` | Yes (`ping`) | `200` | `503` |

- `/health` is the **liveness** endpoint used by the UptimeRobot backend monitor.
- `/health/ready` is the **database readiness** endpoint, kept separate so a
  database problem does not make the whole application look dead.
- Neither endpoint requires a JWT, API key or cookie.
- Neither endpoint exposes credentials, connection strings, hostnames, database
  names or stack traces.

The endpoints are implemented in
[`backend/app/routes/health_routes.py`](backend/app/routes/health_routes.py) and
registered in
[`backend/app/__init__.py`](backend/app/__init__.py).

---

## 2. `GET /health` — liveness endpoint

### Request

```http
GET /health HTTP/1.1
Host: <BACKEND_DOMAIN>
Accept: application/json
```

No `Authorization` header is needed. UptimeRobot sends a plain GET request from
its own servers, so browser CORS rules do not apply to this monitor.

### Successful response

```http
HTTP/1.1 200 OK
Content-Type: application/json
Cache-Control: no-store

{"status":"healthy","service":"Faculty Profile Builder API"}
```

The JSON keys are exactly `status` and `service`. The response stays small and
does not touch MongoDB, so it is cheap to call every 5 minutes.

### Why it does not ping MongoDB

A liveness check answers one question: **is the Flask process able to answer
HTTP requests?** If `/health` returned 503 whenever MongoDB was briefly slow, a
monitor could page you for a transient database issue even though the web
process is fine. The database check belongs in a separate readiness endpoint.

### What it does not expose

- No MongoDB URI, username, password or database name.
- No Flask secret, JWT secret or environment values.
- No Python version, server header details, file paths or stack traces.
- No user data.

The `Cache-Control: no-store` header prevents a proxy or CDN from serving a
stale "healthy" response.

---

## 3. `GET /health/ready` — database readiness endpoint

### Request

```http
GET /health/ready HTTP/1.1
Host: <BACKEND_DOMAIN>
Accept: application/json
```

### Database reachable

```http
HTTP/1.1 200 OK
Content-Type: application/json
Cache-Control: no-store

{"status":"ready","database":"connected"}
```

### Database unreachable

```http
HTTP/1.1 503 Service Unavailable
Content-Type: application/json
Cache-Control: no-store

{"status":"not_ready","database":"disconnected"}
```

The endpoint runs MongoDB's lightweight `ping` command. It does not read or
write application collections. The detailed exception is written only to the
server log, never to the HTTP response.

### Should UptimeRobot monitor this endpoint?

The two required monitors in this project are:

1. Frontend root URL.
2. Backend `/health`.

That satisfies the requirement of a lightweight uptime signal. You may add an
**optional third monitor** on `/health/ready` if you want a separate alert when
MongoDB is unavailable. If you do, expect HTTP 200 normally and treat HTTP 503
as a database incident. Do not replace the `/health` monitor with
`/health/ready`; the liveness and readiness signals answer different questions.

---

## 4. Behavior when MongoDB is down

| Situation | `/health` | `/health/ready` | UptimeRobot backend monitor |
| --- | --- | --- | --- |
| Flask and MongoDB healthy | `200 healthy` | `200 ready` | Up |
| Flask running, MongoDB unreachable | `200 healthy` | `503 not_ready` | Up (liveness only) |
| Flask not running / crashed | Connection error | Connection error | Down |
| Flask still starting | Connection error or timeout | Connection error or timeout | Down until ready |

If MongoDB is down **when the backend starts**, the existing application
startup may fail while it creates indexes. The hosting platform will show the
backend as unavailable until MongoDB is reachable and the process starts. This
is existing application behavior and is documented in the deployment checklist.

---

## 5. Error handling and security

- **No authentication:** both routes are intentionally public. They contain no
  sensitive data.
- **Correct status codes:** `200` for success, `503` for database
  unavailability, `405` for unsupported methods.
- **Generic errors:** the application-wide error handler returns a generic JSON
  message and does not leak tracebacks.
- **Security headers:** the existing `after_request` handler adds
  `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and
  `Referrer-Policy: no-referrer`.
- **No caching:** both health responses use `Cache-Control: no-store`.
- **No new dependencies:** the endpoints use Flask's built-in `jsonify` and the
  existing PyMongo client.
- **CORS:** health endpoints are not under `/api/*`, so the API's CORS policy
  does not add cross-origin headers to them. UptimeRobot does not need CORS
  because it calls the URL server-to-server.

---

## 6. Local testing

### 6.1 Start the backend

```powershell
cd C:\facultyyyy\backend
python run.py
```

The API listens on `http://127.0.0.1:5000` by default.

### 6.2 Check `/health` in a browser

Open:

```text
http://127.0.0.1:5000/health
```

Expected:

```json
{"status":"healthy","service":"Faculty Profile Builder API"}
```

### 6.3 Check with PowerShell

```powershell
$response = Invoke-WebRequest -Uri "http://127.0.0.1:5000/health" -UseBasicParsing
$response.StatusCode
$response.Content
```

Expected status code: `200`.

### 6.4 Check with `curl.exe`

```powershell
curl.exe -i http://127.0.0.1:5000/health
```

### 6.5 Check readiness

```powershell
$response = Invoke-WebRequest -Uri "http://127.0.0.1:5000/health/ready" -UseBasicParsing
$response.StatusCode
$response.Content
```

Expected with MongoDB running:

```json
{"status":"ready","database":"connected"}
```

### 6.6 Automated tests

From `backend/`:

```powershell
python -m pytest tests/test_health.py -q
```

Expected:

```text
7 passed
```

Run the full regression suite:

```powershell
python -m pytest
```

The health tests cover:

- exact `/health` JSON and HTTP 200,
- no authentication requirement,
- no database/secret details in the response,
- `/health` staying 200 when MongoDB is unavailable,
- `/health/ready` returning 200 when connected,
- `/health/ready` returning 503 when disconnected,
- HTTP 405 for unsupported methods,
- existing protected API routes still returning 401 without a token.

### 6.7 Verify the frontend still starts

```powershell
cd C:\facultyyyy
npm run dev
```

Open `http://localhost:3000/`. The public landing page should render. Then check
that login and a protected page still communicate with Flask through
`VITE_API_BASE_URL`.

---

## 7. Production notes

- The production entry point is [`backend/wsgi.py`](backend/wsgi.py); gunicorn
  runs `wsgi:app`.
- `wsgi.py` defaults to the production configuration, so an unset `FLASK_ENV`
  does not silently start development mode.
- Production requires strong `SECRET_KEY` and `JWT_SECRET_KEY` values (at least
  16 characters). Startup fails with a clear error if they are missing or weak.
- `AUTO_SEED` is always false in production, so demo accounts are never created
  automatically.
- The hosting platform's own health-check path (if it has one) should also be
  `/health`.
- Use HTTPS in production. A monitor on `http://` may be redirected; configure
  the final HTTPS URL directly.

---

## 8. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `404` on `/health` | Old backend version, wrong host, or path typo | Deploy the current code; use exactly `/health` |
| `500` on `/health` | Application failed before routing | Check hosting logs; restart the service |
| `/health` is 200 but `/health/ready` is 503 | MongoDB is unreachable | Check `MONGODB_URI`, Atlas network access and database status |
| `401`/`403` on `/health` | A proxy, firewall or platform rule protects the path | Make `/health` public |
| Response is cached/old | A proxy cached the response | Confirm `Cache-Control: no-store` is present |
| `405` in a browser | The URL was opened with an unsupported method or a form POST | Use a normal GET request |
| UptimeRobot says Down but curl says 200 | Monitor uses the wrong URL, HTTP instead of HTTPS, or an old deploy | Edit the monitor URL and re-check |

---

## 9. Related documents

- [`UPTIMEROBOT_SETUP.md`](UPTIMEROBOT_SETUP.md) — creating and verifying the two
  monitors.
- [`DEPLOYMENT_CHECKLIST.md`](DEPLOYMENT_CHECKLIST.md) — everything to do before
  and after deployment.
- [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md) — full API conventions.
- [`backend/README.md`](backend/README.md) — backend setup, environment and
  testing.
