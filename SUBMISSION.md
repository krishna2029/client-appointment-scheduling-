# Submission

Hosted acceptance completed on 3 December 2026 using synthetic records.

## Links

- **GitHub repository** [Clinic Appointment Scheduling System](https://github.com/krishna2029/client-appointment-scheduling-), branch `main`.
- **Live application** [Clinic Scheduler on Render](https://client-schedular.onrender.com)

## Notes for the reviewer

The hosted demo uses India Standard Time (UTC+05:30). It contains synthetic patients, availability, the main booking states, care-team notes and eight weeks of dashboard outcomes. The seeded alert examples age out when their scheduled times pass. A new requested booking within 24 hours shows the alert workflow.

Render Free can sleep after 15 minutes without traffic. The first visit after sleep can take about a minute. The hosted login was checked over HTTPS. [Render Free hosting](https://render.com/docs/free#spinning-down-on-idle)

## Demo credentials

| Role | Email | Password |
|------|-------|----------|
| Front desk | `demo-desk@example.com` | Shared demo password below |
| Provider (Ajay Gupta) | `demo-provider-ajay@example.com` | Shared demo password below |
| Provider (Delip Joshi) | `demo-provider-delip@example.com` | Shared demo password below |
| Provider (Amit Singh) | `demo-provider-amit@example.com` | Shared demo password below |

Shared disposable password for these synthetic reviewer accounts: `Clint1@001`. All four sign-ins were verified on Render on 3 December 2026.

## Stack

| Layer | What you used | Why |
|-------|---------------|-----|
| Frontend | Django templates, Bootstrap 5, Chart.js, FullCalendar | Server-rendered workflows with charts and a read-only calendar |
| Backend | Python 3.14, Django 5.2, Gunicorn, WhiteNoise | Built-in authentication, scoped ORM queries and transactions, served with collected static files |
| Database | SQLite locally, PostgreSQL for deployment | `DATABASE_URL` selects PostgreSQL via Psycopg |
| Hosting | Render Free and Supabase Free | Render serves Django over HTTPS. Supabase stores the synthetic data. |

## Goal checklist

Each goal was exercised on the hosted application during acceptance. In the final local recheck at `0e0c81b`, SQLite passed 122 tests with two PostgreSQL-only tests skipped. Disposable PostgreSQL 18.2 passed all 124. Django checks, migrations, production settings and static collection also passed. A separate hosted recheck confirmed sign-in and sign-out, role restrictions, the charts, IST calendar, and two fresh synthetic alerts. See the [acceptance and verification record](docs/plan.md#final-submission-recheck).

| # | Goal | Status | Notes |
|---|------|--------|-------|
| 1 | Accounts and roles | Done | Verified all four logins, role-specific landing pages, direct access restrictions and front-desk reassignment. |
| 2 | Appointment slots | Done | Created, edited, archived and restored slots. Booking kept the original slot ID. Duplicate booking and overlapping slots were rejected. Booked archive preserved history. |
| 3 | Visit notes | Done | Two providers added notes in order. The author could edit their own note, and another provider was denied access to the edit form. |
| 4 | Appointment status | Done | Exercised the full visit lifecycle, invalid transitions, cancellation reason validation and the no-show time rule. |
| 5 | Care team | Done | Added multiple supporters, checked that scheduled and supported bookings appeared in each provider's list, and verified loss of access after removal. |
| 6 | Find appointments | Done | Combined filters with a case-insensitive patient search, checked the exact match count and followed a second page with sorting preserved. Verified the calendar's role scope and provider filter. |
| 7 | Bulk availability and day CSV | Done | Ran a recurring batch with three slots created and one booking collision skipped. Verified the filtered CSV download and provider access denial. |
| 8 | Dashboard | Done | Both roles rendered the KPI cards, provider and status charts, and eight-week no-show series in Chrome. |
| 9 | Immutable appointment history | Done | Read the ordered timeline with actors, status changes, care-team changes, cancellation reason and notes. Existing automated coverage verifies that event edit and delete routes are unavailable. |
| 10 | Unconfirmed alerts | Done | Verified badge and list agreement, early dismissal, live reappearance in the final hour and persistent dismissal during that hour. |

## How much time did you actually spend?

12 hours of overall project effort, covering planning, studying, implementation, review, manual testing and deployment. The per-task minutes are recorded AI-assisted implementation sessions. My personal time breakdown by task is incomplete. See the [session log and release plan](docs/plan.md).

## What would you do next, with another 12 hours?

I would automate the browser checks for booking, role permissions and alerts, then profile the overlap query, appointment search and dashboard with a larger synthetic dataset. The measurements would help decide which indexes or query changes are worth adding.

## What are you least happy with in this codebase, and why?

The overlap check is the part I am least happy with. It fetches candidate rows whose starts precede the proposed end and compares their end times in Python. The behavior is easy to follow, but the scan can grow as a provider's schedule history grows.

## Known limitations

- Dashboard charts and the calendar use pinned CDN scripts. The dashboard also exposes its values in tables, and the appointment and availability lists remain usable if those scripts fail to load.
- Seeded alert examples age out as their scheduled times pass. A new requested booking through the front-desk workflow creates a current alert.
- The appointment timeline is read-only through the application and Django admin. Database operators still have direct access to the underlying tables.
- Render served static files matching GitHub `main` at the final check. The public app does not expose the exact deployed Git SHA.
