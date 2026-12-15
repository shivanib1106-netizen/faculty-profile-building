# UptimeRobot Setup Guide

> **Current status: NOT deployed and NOT monitored.**
> This guide prepares the project for monitoring. No monitor is active yet.
> Replace every `<PLACEHOLDER>` with your real URL only **after** deployment,
> and do not claim monitoring is active until UptimeRobot shows both monitors
> as **Up**.

---

## 1. What is UptimeRobot?

UptimeRobot is a free/paid external monitoring service. It requests a URL from
its own servers at a fixed interval (for example every 5 minutes) and records
whether the response arrived with the expected HTTP status code.

If the URL stops returning the expected status, UptimeRobot can:

- mark the monitor as **Down**,
- send an email (or another alert),
- keep a response-time and uptime history,
- notify you again when the site recovers.

UptimeRobot is **outside** your project. Nothing in this repository starts or
activates it. You create the monitors in the UptimeRobot dashboard after the
application has a public HTTPS address.

---

## 2. Why this project needs two monitors

The project has two independently deployable parts:

| Part | Technology | What a visitor loads |
| --- | --- | --- |
| Frontend | React + Vite static build | HTML, CSS and JavaScript |
| Backend | Flask REST API + MongoDB | JSON API responses |

A frontend can return HTTP 200 while the API behind it is down. Monitoring only
the frontend would therefore miss a broken login, score calculation or report.
Monitoring only the backend would miss a broken hosting/static deployment.

That is why the project uses **two independent HTTP(s) monitors**:

1. **Frontend monitor** — checks that the React site loads.
2. **Backend monitor** — checks the Flask liveness endpoint `/health`.

The backend also has a separate database readiness endpoint (`/health/ready`).
It is intentionally **not** the primary monitor; see
[`HEALTH_CHECK_DOCUMENTATION.md`](HEALTH_CHECK_DOCUMENTATION.md) for why.

---

## 3. Before you start

Complete these prerequisites first:

- [ ] The frontend is deployed and opens in a browser over **HTTPS**.
- [ ] The backend is deployed and reachable over **HTTPS**.
- [ ] `https://<BACKEND_DOMAIN>/health` returns HTTP 200 with
      `{"status":"healthy","service":"Faculty Profile Builder API"}`.
- [ ] You have a UptimeRobot account and access to the alert email inbox.
- [ ] You know the production URLs. Do **not** use `localhost`, `127.0.0.1`,
      a Vercel/Netlify preview URL or a temporary tunnel URL.
- [ ] You are not putting passwords, tokens or API keys in a monitor URL.

Useful placeholders used throughout this repository:

| Placeholder | Meaning | Example shape |
| --- | --- | --- |
| `<FRONTEND_DOMAIN>` | Public React site host | `faculty.example.edu` |
| `<BACKEND_DOMAIN>` | Public Flask API host | `faculty-api.example.edu` |

The examples are only shapes. They are not real URLs and must not be copied as
if they were deployed.

---

## 4. Recommended monitor configuration

| Setting | Monitor 1 — Frontend | Monitor 2 — Backend |
| --- | --- | --- |
| Friendly name | `Faculty Profile Builder - Frontend` | `Faculty Profile Builder - Backend` |
| Monitor type | HTTP(s) | HTTP(s) |
| URL | `https://<FRONTEND_DOMAIN>/` | `https://<BACKEND_DOMAIN>/health` |
| Monitoring interval | 5 minutes | 5 minutes |
| HTTP method | GET | GET |
| Expected status | HTTP 200 | HTTP 200 |
| Authentication | None | None |
| Timeout | 30 seconds (or UptimeRobot's default) | 30 seconds (or UptimeRobot's default) |
| Alert contact | Your verified email | Your verified email |

The free UptimeRobot plan's available intervals and limits can change. If the
dashboard does not offer 5 minutes on your plan, choose the closest available
interval and note it in your project report.

Do **not** configure a keyword check for the frontend unless you deliberately
want to detect a specific piece of text. The root page is enough for an uptime
check. For the backend, the JSON contract is stable and can optionally be
checked with a keyword if your plan supports it.

---

## 5. Create Monitor 1 — Frontend

The UptimeRobot dashboard can change its layout. The steps below describe the
usual flow.

1. Sign in at <https://uptimerobot.com/>.
2. Choose **Add New Monitor** (or **New Monitor**).
3. Set **Monitor Type** to **HTTP(s)**.
4. Enter the friendly name exactly:
   `Faculty Profile Builder - Frontend`.
5. Enter the URL:
   `https://<FRONTEND_DOMAIN>/`
6. Set the monitoring interval to **5 minutes**.
7. Leave authentication disabled. The public landing page does not require a
   login.
8. Select your verified email as the alert contact.
9. Save the monitor.
10. Confirm the monitor appears in the dashboard and eventually shows **Up**.

Why the root URL?

- `/` is the public landing page for signed-out visitors.
- It is the page a real visitor sees first.
- It does not require a token, so the monitor never needs credentials.

Do not use `/login` for the frontend monitor. If the React router is configured
correctly, `/login` also loads, but `/` is the simplest and most representative
health signal for the static site.

---

## 6. Create Monitor 2 — Backend

1. In UptimeRobot, choose **Add New Monitor** again.
2. Set **Monitor Type** to **HTTP(s)**.
3. Enter the friendly name exactly:
   `Faculty Profile Builder - Backend`.
4. Enter the URL:
   `https://<BACKEND_DOMAIN>/health`
5. Set the monitoring interval to **5 minutes**.
6. Leave authentication disabled. `/health` is public by design and returns no
   confidential information.
7. Select the same verified email (or a separate operations email).
8. Save the monitor.
9. Confirm it shows **Up** and that the response is HTTP 200.

Important details:

- Use `/health`, not `/api/health` and not `/health/ready` for this main monitor.
- `/health` checks that the Flask process is alive and lightweight.
- `/health/ready` checks MongoDB and returns HTTP 503 when the database is
  unreachable. It can be added as an optional third monitor if database outages
  should page you separately.
- If the hosting platform asks for a **health check path**, use `/health` there
  too.

---

## 7. Configure email alerts

1. Open **My Settings** (or **Account Settings**) in UptimeRobot.
2. Open **Alert Contacts**.
3. Add the email address that should receive downtime alerts.
4. Open the verification email and click the verification link.
5. Return to each monitor and confirm the alert contact is attached.
6. Enable **Alert when down**.
7. Enable **Alert when back up** if available.
8. Optionally enable a repeat/reminder notification so you are reminded if the
   outage continues.
9. Use UptimeRobot's **Test notification** feature if it is available, so you
   know the email path works before a real outage.

Keep the alert email separate from the email used for application logins if
possible. That avoids losing monitoring alerts when an account is locked.

---

## 8. Verify monitoring after deployment

Do this only after the public URLs exist.

### 8.1 Verify the URLs manually first

From PowerShell:

```powershell
Invoke-WebRequest -Uri "https://<FRONTEND_DOMAIN>/" -UseBasicParsing |
  Select-Object StatusCode

Invoke-WebRequest -Uri "https://<BACKEND_DOMAIN>/health" -UseBasicParsing |
  Select-Object StatusCode, Content
```

With `curl.exe`:

```powershell
curl.exe -i "https://<FRONTEND_DOMAIN>/"
curl.exe -i "https://<BACKEND_DOMAIN>/health"
```

Expected backend result:

```http
HTTP/1.1 200 OK
Content-Type: application/json

{"status":"healthy","service":"Faculty Profile Builder API"}
```

### 8.2 Verify inside UptimeRobot

- [ ] Both monitors exist with the exact names from Section 4.
- [ ] Both URLs use `https://`.
- [ ] Both intervals are 5 minutes (or the closest plan option).
- [ ] The frontend monitor shows **Up**.
- [ ] The backend monitor shows **Up**.
- [ ] The backend monitor's last response code is **200**.
- [ ] Response-time history is being recorded.
- [ ] The alert email is verified and attached to both monitors.
- [ ] A test notification was received (if the plan allows it).

Only after these checks may you say that monitoring is active.

---

## 9. Common problems

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Frontend monitor is Down with 404 | The host is not serving `index.html` at `/` | Check the host's root directory and build output (`dist/`) |
| Frontend loads at `/` but deep links return 404 | SPA rewrite is missing | Add the rewrite for your host; see `DEPLOYMENT_CHECKLIST.md` |
| Backend monitor is Down with 404 | Wrong path (`/api/health`, trailing typo) | Use exactly `https://<BACKEND_DOMAIN>/health` |
| Backend monitor is Down with 502/503 | Server crashed, is starting, or MongoDB is unavailable | Check hosting logs; check `/health/ready` |
| Backend monitor is Down with 401/403 | A proxy or platform added authentication | Make `/health` public; do not protect it with a login |
| Backend monitor is Down with SSL error | Certificate or custom domain not ready | Wait for SSL issuance; check the host's domain settings |
| Monitor flips Up/Down | Cold starts or aggressive timeout | Use a paid always-on instance or increase the timeout if the plan allows |
| Alert email never arrives | Contact not verified or not attached | Verify the email and attach it to each monitor |
| Frontend is Up but login fails | API URL, CORS or backend is broken | Check `VITE_API_BASE_URL`, `CORS_ORIGINS` and browser console |

---

## 10. Maintenance and security notes

- Pause monitors during planned maintenance if you do not want false alerts.
- Never put secrets in monitor URLs. URLs can appear in logs and dashboards.
- `/health` is public by design; it exposes only the service name and status.
- `/health/ready` is also public but exposes only connected/disconnected state.
- Do not expose MongoDB connection strings, environment variables or stack
  traces through any health endpoint.
- Keep the backend on HTTPS. UptimeRobot can follow redirects, but a direct
  HTTPS 200 is the cleanest configuration.
- If you add a status page, review what it publishes before sharing it.
- Re-check monitor settings after changing domains, hosts or deployment
  platforms.

---

## 11. Final checklist

- [ ] Frontend deployed at `https://<FRONTEND_DOMAIN>/`.
- [ ] Backend deployed at `https://<BACKEND_DOMAIN>/health`.
- [ ] Manual checks return HTTP 200.
- [ ] Monitor 1 created: `Faculty Profile Builder - Frontend`.
- [ ] Monitor 2 created: `Faculty Profile Builder - Backend`.
- [ ] Both use HTTP(s), GET, 5-minute interval and expect HTTP 200.
- [ ] Alert email verified and attached.
- [ ] Both monitors show **Up**.
- [ ] Monitoring activation date recorded in the project report.
- [ ] No real URL or secret committed to Git.

> Reminder: until the two monitors show **Up** in UptimeRobot, the project is
> prepared for monitoring but is **not monitored**.
