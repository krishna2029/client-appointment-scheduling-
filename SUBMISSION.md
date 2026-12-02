# Submission

Release draft. The developer reported a successful Render deploy. The public URL and live sign-in checks are pending.

## Links

- **GitHub repository** [Clinic Appointment Scheduling System](https://github.com/krishna2029/client-appointment-scheduling-), branch `main`.
- **Live application** Pending public URL and live verification.

## Notes for the reviewer

The seed creates four synthetic accounts, patients, availability, examples of every booked status, an appointment with two authors' notes, and eight weeks of dashboard outcomes. The alert examples are scheduled relative to the first successful seed. See the [free hosting and verification guide](docs/deployment.md).

## Demo credentials

| Role | Email | Password |
|------|-------|----------|
| Front desk | `demo-desk@example.com` | Pending live sign-in check |
| Provider | `demo-provider-avery@example.com` | Pending live sign-in check |
| Provider | `demo-provider-riley@example.com` | Pending live sign-in check |
| Provider | `demo-provider-morgan@example.com` | Pending live sign-in check |

These email addresses come from the seed command. The disposable demo password is supplied at seed time and should be shared with the reviewer through the handoff.

## Stack

| Layer | What you used | Why |
|-------|---------------|-----|
| Frontend | Django templates, Bootstrap 5, Chart.js, FullCalendar | Server-rendered workflows with charts and a read-only calendar |
| Backend | Python 3.14, Django 5.2, Gunicorn, WhiteNoise | Built-in authentication, scoped ORM queries and transactions, served with collected static files |
| Database | SQLite locally, PostgreSQL for deployment | `DATABASE_URL` selects PostgreSQL via Psycopg |
| Hosting | Render Free and Supabase Free | Supabase seed and Render deploy reported successful. Public URL and live verification are pending. |

## Goal checklist

The statuses below describe implementation and local test evidence. The live checks are listed in [the release plan](docs/plan.md#release-handover).

| # | Goal | Status | Notes |
|---|------|--------|-------|
| 1 | Accounts and roles | Done locally | Email sign-in and server-side role checks in [accounts tests](accounts/tests.py) and [booking tests](scheduling/test_appointments.py) |
| 2 | Appointment slots | Done locally | Creation, editing, archive and restore in [availability tests](scheduling/test_availability.py). Same-row booking in [booking tests](scheduling/test_appointments.py). |
| 3 | Visit notes | Done locally | Chronological notes, author-only editing and archived notes in [care-team tests](scheduling/test_care_team.py) |
| 4 | Appointment status | Done locally | Guarded transitions, cancellation reason and no-show time check in [booking tests](scheduling/test_appointments.py) |
| 5 | Care team | Done locally | Scheduling and supporting provider visibility and mutation permissions in [care-team tests](scheduling/test_care_team.py) |
| 6 | Find appointments | Done locally | Server-side search, filters, sorting, counts and pagination in [list tests](scheduling/test_appointment_list.py). Role-scoped [calendar tests](scheduling/test_calendar.py). |
| 7 | Bulk availability and day CSV | Done locally | Recurring batches, collision reports and front-desk-only daily export in [schedule tests](scheduling/test_bulk_schedule.py) |
| 8 | Dashboard | Done locally | Scoped KPIs, provider and status breakdowns and eight weeks of no-show rates in [dashboard tests](dashboard/tests.py) |
| 9 | Immutable appointment history | Done locally | Read-only timeline and event coverage in [timeline tests](scheduling/test_timeline.py). Atomic audit writes in [booking tests](scheduling/test_appointments.py). |
| 10 | Unconfirmed alerts | Done locally | 24-hour window, per-user dismissals and final-hour reappearance in [alert tests](scheduling/test_alerts.py) |

## How much time did you actually spend?

Earlier implementation and verification sessions total about 68 minutes. Production preparation added about nine minutes from the first edit through verification and documentation. The full project total, including planning, developer review and delivery, is pending. See [the session log and release plan](docs/plan.md).

## What would you do next, with another 12 hours?

Verify the hosted submission first. Then measure the appointment list, calendar feed and dashboard on a larger synthetic dataset using the same required workflows.

## What are you least happy with in this codebase, and why?

The remaining verification gap is the connection through the hosted Supabase pooler and Render's production runtime. The eight-week sample and upcoming alerts also age with the calendar and need a timely demo walkthrough.
