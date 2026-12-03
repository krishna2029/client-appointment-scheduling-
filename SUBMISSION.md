# Submission

Production acceptance completed on 3 December 2026 with synthetic records on the hosted demo.

## Links

- **GitHub repository** [Clinic Appointment Scheduling System](https://github.com/krishna2029/client-appointment-scheduling-), branch `main`.
- **Live application** [Clinic Scheduler on Render](https://client-schedular.onrender.com)

## Notes for the reviewer

The seed creates four synthetic accounts, patients, availability, examples of every booked status, an appointment with two authors' notes, and eight weeks of dashboard outcomes. The alert examples are scheduled relative to the first successful seed. See the [free hosting and verification guide](docs/deployment.md).

The hosted patient directory was updated and checked on 3 December 2026. The three original synthetic patients now appear as Priya Sharma, Rohan Iyer and Meera Singh.

The hosted clinic schedule uses India Standard Time (UTC+05:30).

Render Free can sleep after 15 minutes without inbound traffic. Render documents a wake-up of about one minute. On 3 December 2026, the first HTTPS probe reached the Django login form in 0.33 seconds with no wake-up screen, so it measured an awake response. [Render Free hosting](https://render.com/docs/free#spinning-down-on-idle)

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

Each goal was exercised on the hosted application during acceptance. The current local SQLite suite passed 122 tests and skipped two PostgreSQL-only tests. The earlier disposable PostgreSQL 18.2 run passed all 121 tests in that revision. See the [acceptance record](docs/plan.md#3-december-2026--public-acceptance) for the distinction between hosted checks and automated coverage.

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

12 hours in total, as confirmed by the developer, including planning, implementation, testing and deployment. The dated implementation and verification timings are partial logs within that total. See the [session log and release plan](docs/plan.md).

## What would you do next, with another 12 hours?

Measure the appointment list, calendar feed and dashboard on a larger synthetic dataset. Use those measurements to decide where indexes or query changes would help, then test competing scheduling writes under a larger PostgreSQL workload.

## What are you least happy with in this codebase, and why?

The shared overlap check fetches candidate rows whose starts precede the proposed end and compares their end times in Python. It is straightforward to follow and works for the clinic-sized dataset, but the candidate scan can grow for a busy provider.

## Known limitations

- Dashboard charts and the calendar use pinned CDN scripts. The dashboard also exposes its values in tables, and the appointment and availability lists remain usable if those scripts fail to load.
- Seeded alert examples age out as their scheduled times pass. A new requested booking through the front-desk workflow creates a current alert.
- The appointment timeline is read-only through the application and Django admin. Database operators still have direct access to the underlying tables.
