# Plan

Answer each of these, in your own words.

- How did you break the work into sessions?
- What order did you build in, and why that order?
- What did you estimate versus what it actually took?
- What did you cut when you ran short?

## 29 November 2026 — Django foundation and accounts

First, inspect the checkout and environment without changing files. After the developer approved the plan, build the Django scaffold and set the custom user before taking the first migration. Verify both clinic roles and the admin account forms before moving on to clinic-facing pages.

The implementation and verification session took about seven minutes. No slice-specific estimate was recorded. Clinic-facing login and route authorization are the next slice.

## 29 November 2026 — Clinic authentication and roles

Reviewed the committed accounts foundation, wired Django's login and logout views, then added role checks and the two dashboard destinations. Ran the full suite before moving on to patient and provider records. The work took about four minutes. No slice-specific estimate was recorded.

## 30 November 2026 — Patient records and provider directory

Verified the previous commit and applied migrations, then built patient records, the front-desk directory and the synthetic seed command. Reviewed and applied the patient migration, checked migration consistency and ran the full test suite. The session took about five minutes. No slice-specific estimate was recorded. Availability slots are the next slice.

## 1 December 2026 — Provider availability

Reviewed the Task 4 baseline, then built the appointment model and transactional availability service before adding forms, role checks and templates. Reviewed and applied the migration, ran the complete suite and exercised simultaneous writes in a disposable SQLite database. The session took about seven minutes. No slice-specific estimate was recorded. Booking and status changes are the next slice.

## 1 December 2026 — Appointment booking and status lifecycle

Reviewed the committed availability slice and reused its provider locks and overlap checks. Implemented the transition and audit rules, connected the appointment pages, and verified the migration, rollback behavior and a booking race. The session took about nine minutes. No slice-specific estimate was recorded. Supporting providers and visit notes are the next slice.

## 1 December 2026 — Supporting providers and visit notes

Verified the committed booking baseline, then added the care-team relationship, notes and audit payloads. Kept appointment read access separate from scheduling permissions, and verified the assignment and note workflows and rollback before moving on. The session took about six minutes. No slice-specific estimate was recorded. The server-side appointment list is next.

## 2 December 2026 — Server-side appointment list

Verified the Task 7 commit, then extended its scoped appointment list with validated GET filters, sort options and pagination. Ran the full suite and checked the database queries for a rendered page. The session took about five minutes. No slice-specific estimate was recorded. Bulk availability and daily CSV export are next.

## 2 December 2026 — Bulk availability and daily CSV export

Verified the committed appointment list and reused the scheduling conflict policy and local date boundaries. Implemented the recurrence form, batch transaction and CSV export, then verified both paths against SQLite. The session took about six minutes. No slice-specific estimate was recorded. The next slice is the audit timeline display.

## 2 December 2026 — Immutable timeline

Reviewed which scheduling actions already write events, then connected those records to the protected appointment detail. Verified the history display, visibility, unavailable edit and delete routes, and existing rollback tests. The session took about three minutes through verification. Unconfirmed appointment alerts are next.

## 2 December 2026 — Unconfirmed appointment alerts

Started after committing the timeline. Added the dismissal migration, shared alert query, list and badge, then tested the clock boundaries and role checks. Isolated the test clock from session expiry and reran the full suite. The slice took about five minutes through verification. Dashboard analytics are next.

## 2 December 2026 — Dashboard analytics

Built the database aggregates and documented which metrics include archives, then added charts and table fallbacks. Verified timezone boundaries, role scoping and chart initialization in Chrome. The slice took about five minutes through verification. Calendar and table navigation are next.

## 2 December 2026 — Calendar and table interface

Added the bounded schedule feed and calendar navigation while preserving the table queries. The first browser check and test suite caught a SQLite duration-expression error. Fixed the field type and reran Chrome and the full suite. The slice took about six minutes through verification. Deployment and end-to-end verification are next.

## Release handover

The brief suggested about 12 hours across a week. The developer confirmed 12 hours in total. Authentication and shared data came first, followed by scheduling writes and audit records, then reporting and release checks. The dated sessions record shorter implementation and verification intervals within that total. Stretch features such as reminders and patient self-service were excluded so the release could focus on the ten mandatory workflows.

The last feature commit is `a8cb0a7` on `main`. The 12 recorded implementation and verification sessions from the foundation through the calendar add up to about 68 minutes. This subtotal excludes planning, Antigravity setup, developer review, Git operations and later release work.

1. **Verify the current baseline.** Read the assignment and local handover first, then run the commands below. Keep SQLite for local development and use a separate PostgreSQL test database for backend verification. Preserve existing migrations and do not reset the local database.
2. **Prepare deployment and demo data.** The idempotent `seed_demo` uses the scheduling services to create availability, every booking state, a supporting provider, notes and events, two alert examples and eight weeks of reporting data. Follow the [deployment guide](deployment.md) to set up the free services and keep secrets in the environment.
3. **Verify the production backend before exposing the service.** Use a disposable PostgreSQL cluster for migrations, the full suite and independent-connection races. Reserve the Supabase deployment database for migrations, seeding and interactive verification.
4. **Run end-to-end checks with synthetic data.** Use one front-desk account and three provider accounts on the deployed URL. Record the tested commit, backend, URL, role, expected result, actual result and reproducible failures. Use the ten-goal checklist below. Verify remote static files, CSRF POSTs, sign-in, download headers and development settings being disabled on the deployed site.
5. **Finish submission.** Record the confirmed free host, verified URL, disposable reviewer demo logins and any measured cold-start behavior in `SUBMISSION.md`. Keep service credentials private. Confirm the overall effort and reviewer reflections with the developer. If hosting cannot be completed, record the actual attempt and blocker. Keep commit history incremental and fix demonstrated release blockers within the assignment scope.

### Local baseline commands

Run from the repository on Windows PowerShell. The existing virtual environment is sufficient.

```powershell
git status --short --branch
git log -3 --oneline
.\.venv\Scripts\python.exe -B manage.py check
.\.venv\Scripts\python.exe -B manage.py showmigrations
.\.venv\Scripts\python.exe -B manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe -B manage.py migrate --check
.\.venv\Scripts\python.exe -B manage.py test --verbosity 1
```

Use `manage.py check --deploy` with the production settings before release. At the handover it ran with the local settings and reported `security.W004`, `W008`, `W009`, `W012`, `W016` and `W018`. These cover HSTS, HTTPS redirect, secret key, secure cookies and debug mode. Resolve them for the selected host and record any deliberate proxy-specific configuration.

For an interactive local check, set `CLINIC_DEMO_PASSWORD` in the current shell to a disposable demo password, run `.\.venv\Scripts\python.exe -B manage.py seed_demo`, then run `.\.venv\Scripts\python.exe -B manage.py runserver`. Open `http://127.0.0.1:8000/accounts/login/` and use a demo email from `SUBMISSION.md`. The seed preserves existing passwords and appointment edits.

### 2 December 2026 — Production preparation

About nine minutes elapsed from the first settings edit through implementation, verification and release documentation. The app is prepared for manual hosting. The public services, reviewer credential handoff and public browser checks are pending.

| Where | Command, using `.\.venv\Scripts\python.exe -B` | Result |
|---|---|---|
| Local SQLite | `manage.py check`, `manage.py makemigrations --check --dry-run`, `manage.py migrate --check` | No issues, no changes, no pending migrations |
| Local SQLite | `manage.py test --verbosity 1` | 119 passed, two row-lock tests skipped, 81.102 seconds |
| Disposable PostgreSQL 18.2 | `manage.py migrate --noinput`, `manage.py migrate --check`, `manage.py makemigrations --check --dry-run` | All migrations applied from empty, no pending or generated migrations |
| Disposable PostgreSQL 18.2 | `manage.py test --verbosity 1 --noinput` | 121 passed in 86.602 seconds, including both independent-connection races and the SQLite subprocess race |
| Production settings | `manage.py check --deploy --fail-level WARNING`, `manage.py collectstatic --noinput` | No unsilenced issues, two deliberate HSTS suggestions silenced, 129 files collected and 387 post-processed |

A smoke check in production settings against the disposable PostgreSQL database ran the seed twice, followed the HTTPS login flow with CSRF enforcement, checked secure session and CSRF cookies and HSTS, loaded a WhiteNoise asset and reached the front-desk dashboard. Both shell scripts passed `bash -n`, and `python -m pip check` found no broken requirements. PostgreSQL verified appointment overlaps, status and audit transactions, calendar interval arithmetic, dashboard week aggregation, alert timing and the existing database constraint tests. Supabase pooler authentication, hosted TLS and network behavior, Gunicorn startup inside Render and the public application remain unverified.

### End-to-end acceptance checklist

| # | Verify on the deployed URL |
|---|---|
| 1 | Sign in and out as front desk and all three providers. Verify that provider attempts to book, confirm, cancel, reassign or modify another provider's availability are denied. |
| 2 | Create and edit availability, book the same row, reject an overlap, then check archive and restore with history intact. |
| 3 | Add notes as scheduler and supporter. Check chronological order, author-only editing and front-desk read access. |
| 4 | Exercise Requested → Confirmed → Checked In → Completed. Check cancellation reason, blocked cancellation after check-in and no-show before and after scheduled start. |
| 5 | Assign and remove a supporting provider. Verify scoped access in the list, detail and calendar and deny status mutations based on a supporting assignment. |
| 6 | Combine patient search, filters and sorting. Check exact totals, pagination and unauthorized row exclusion. Verify calendar day/week/month and detail links. |
| 7 | Generate a batch with both free and conflicting times. Verify the created and skipped rows and download a filtered daily CSV. |
| 8 | Verify clinic and provider KPIs, the two breakdown charts, the eight-week series and No data weeks. |
| 9 | Verify actors, timestamps, status changes, cancellation reason, assignments and note events. Check that edit and delete endpoints for events are unavailable. |
| 10 | Verify badge/list agreement, per-user dismissal, final-hour reappearance and alert removal after confirmation or cancellation. Use deterministic tests for exact time boundaries. |

### 3 December 2026 — Public acceptance

- Anonymous HTTPS returned the real login form and a WhiteNoise stylesheet with HTTP 200 and HSTS. The first login request was 0.33 seconds, with the app already awake. GitHub's anonymous repository API confirmed the repository is public and uses `main`.
- Headless Chrome used separate sessions for front desk and each provider. Checked both roles, secure cookies, authenticated POSTs, denied direct access, the booking lifecycle, same-row archive and restore, care teams, note ordering and author-only editing, and timed alerts. Checked the application timeline and its event details.
- Verified server-side search, filtering and page navigation, recurring bulk slot generation with an actual booking collision, and the protected day CSV. Both roles rendered the three Chart.js charts. FullCalendar rendered day, week and month views, accepted the provider filter, and kept unauthorized details out of its feed.
- Used only newly created synthetic records for live writes through the application. Archived the acceptance appointments and slots through the normal workflow, preserving the patient and audit history. The first pagination assertion used the smoke script's current page as the base for a query-only link. It passed after resolving that link against the appointment list URL.
- Separately ran `manage.py check`, `manage.py makemigrations --check --dry-run`, `manage.py migrate --check`, and `manage.py test --verbosity 1` with the local virtual environment. The SQLite run passed 119 tests and skipped the two PostgreSQL-only races in 49.858 seconds. The earlier disposable PostgreSQL run passed all 121. Tests with isolated clocks and database connections supply exact boundary, per-user dismissal, constraint, rollback and concurrency coverage.
- Reviewed the five starter documents, checked relative links, and reviewed tracked content and historical Git blobs for credential and private-data markers. The submission contains the intended disposable reviewer login only. Database and signing credentials stay in the host environment.

### 3 December 2026 — Interface refinement

- Started from `977f581` and captured the original interface with local synthetic data. Built the shared theme and sidebar first, then applied them to dashboard, appointment, calendar, alert and other clinic screens. Implementation took about 14 minutes from the first edit to the last code edit. Browser and static verification followed. This is a separate local review slice after the earlier hosted acceptance.
- Ran `manage.py check`, `manage.py makemigrations --check --dry-run`, `manage.py migrate --check` and `manage.py test --verbosity 1` with `.\.venv\Scripts\python.exe -B`. The SQLite suite reported 122 tests, with 120 passing and two PostgreSQL-only tests skipped. The migration checks found no changes or pending migrations.
- Tested both clinic roles in headless Chrome at 1280px and 390px using a disposable SQLite database. Verified sign-in and sign-out, mobile navigation, chart initialization, calendar views and event links, desktop and mobile page bounds, patient validation and creation, booking and confirmation, bulk collision handling, CSV, and alert dismissal. Before-and-after captures are under the ignored `.venv/ui-review` directory.
- With production settings and an isolated static destination, ran Django's deployment check and collected 130 files. WhiteNoise returned HTTP 200 for the manifest-named theme, chart script and calendar script.

### 3 December 2026 — Indian demo identities

- Updated the seed profiles for three providers and three patients in about three minutes through verification. Ran it twice against the isolated review database, authenticated all three new provider addresses and compared the existing records, passwords, dates and audit events before and after.
- `manage.py check`, `makemigrations --check --dry-run` and `migrate --check` passed. The SQLite suite passed 122 tests and skipped two PostgreSQL-only tests. The new checks cover the in-place update and rejection of ambiguous demo addresses.

### 3 December 2026 — Hosted patients and IST

- Used the hosted front-desk interface to update the three seeded patient rows. Verified the new names and addresses on their original records after saving. Preserved phone numbers and booking links.
- Changed the clinic timezone to Asia/Kolkata and updated the visible time formats. Adjusted tests that assumed UTC form inputs. Verified that the application rejects a slot end that cannot be rendered in the clinic timezone.
- `manage.py check`, `makemigrations --check --dry-run` and `migrate --check` passed. The full SQLite run passed 122 tests and skipped two PostgreSQL-only tests. Chrome at 1280px and 390px verified the dashboard, availability form and calendar in IST, including event links and the feed's `+05:30` timestamps.
- The production deployment check passed with the two existing HSTS suggestions silenced. Static collection produced 130 files, and WhiteNoise served the hashed calendar script. The database and application work took about six minutes through verification.
