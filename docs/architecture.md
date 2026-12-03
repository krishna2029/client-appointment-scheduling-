# Architecture

## Overview

The clinic runs as one Django application. Most work happens through forms and tables, so Django templates, authentication and the ORM cover the main workflows with a single deployment.

| Component | Responsibility | Where it runs |
|---|---|---|
| `config` | Settings, URLs, middleware and WSGI entry point | Django on Render, or the local development server |
| `accounts` | Email sign-in, clinic roles and view authorization | Django |
| `scheduling` | Patients, availability, booking, care teams, notes, history and alerts | Django |
| `dashboard` | Role-scoped counts and weekly reporting | Django and the database |
| Templates, Bootstrap and the shared stylesheet | Forms, tables and a role-aware sidebar with mobile navigation | Rendered by Django, displayed in the browser |
| Chart.js and FullCalendar | Charts and a read-only calendar with links to appointment details | Browser, using pinned CDN scripts |
| SQLite and PostgreSQL | Accounts, appointments, sessions and other persistent records | SQLite locally, Supabase PostgreSQL via the session pooler on Render |

```mermaid
flowchart LR
    B[Staff browser] -->|HTTPS| R[Render proxy]
    R --> G[Gunicorn and Django]
    G --> V[Role-scoped views and forms]
    V --> S[Scheduling services and read queries]
    S --> P[(Supabase PostgreSQL)]
    V -->|HTML, calendar JSON or CSV| B
    G -->|WhiteNoise static assets| B
```

## Request path for booking a patient

1. Front desk opens an availability slot and submits a patient choice to the slot's booking URL. Django checks the session, the clinic role and the CSRF token. The form validates the patient choice.
2. `book_appointment` runs inside a transaction. On PostgreSQL it locks the scheduling provider before locking and re-reading the slot, then checks that the slot is available, unarchived and free of overlapping reserved time. On local SQLite, an immediate write transaction serializes writers. Reassignment locks both providers in primary-key order.
3. The service writes the patient and `REQUESTED` status to the original slot row. The status event is written in the same transaction. A failed event write rolls back the booking.
4. The view redirects successful bookings to appointment detail. If the service rejects a submitted booking, the form displays the reason.

A provider can manage their own unbooked slots and carry out permitted visit transitions on appointments they schedule. A supporting assignment grants visibility and lets a provider add or edit their own notes while authorized. Front desk can confirm, cancel and reassign within the lifecycle rules. Direct URLs and POST requests use the same server-side checks.

## Scheduling views and reporting

- The appointment table applies validated GET filters and a fixed set of sort orders in the database. It shows 20 rows per page and the total match count. The calendar loads only authorized, unarchived events that intersect a requested range of up to 45 days.
- Staff dates, form inputs, calendar labels and report cutoffs use India Standard Time. Stored appointment timestamps represent UTC instants. Front desk can generate recurring slots in one transaction, with collision results per candidate, and download a one-day CSV.
- Dashboard counts use SQL aggregation. Today, current check-ins and upcoming confirmations use unarchived bookings. Weekly no-shows and the current-week breakdowns include archived bookings. The weekly no-show rate uses `NO_SHOW / (NO_SHOW + CHECKED_IN + COMPLETED)` across the current week and the previous seven. Weeks with no eligible outcomes show no data.
- Front desk alerts and the navigation badge share one query. A request appears when its start is more than zero and at most 24 hours away. An early dismissal expires at the start of the final hour. A dismissal made in that hour stays effective for that user until the appointment starts.
- The timeline shows events ordered by time and ID. Audit entries have no application or Django admin edit and delete actions. The database operator retains access to the underlying tables.

## Deployment and demo data

Render runs Gunicorn behind its HTTPS proxy. WhiteNoise serves manifest-named assets collected at build time. Deployment configuration comes from environment variables. Migrations are applied explicitly and checked at startup. The synthetic seed runs separately. It preserves existing passwords and schedule edits and can update recognized earlier demo identities in place. The [deployment guide](deployment.md) covers setup. [SUBMISSION.md](../SUBMISSION.md) gives the verified hosted logins.

## Scope choices

The assignment focuses on staff scheduling, so the project leaves out patient self-service, reminders, billing, waitlists, recurring treatment bookings and room or equipment scheduling. Staff can generate recurring availability. The calendar stays read-only, so booking and status changes continue through the validated forms.
