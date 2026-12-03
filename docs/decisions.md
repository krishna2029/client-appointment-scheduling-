# Decisions

These are the design choices recorded in the planning notes, prompts and implementation history. The developer set the scope, approved the clinic rules and directed the work in slices. Codex assisted with implementation, testing and documentation.

## 1. Keep one Django application

I chose Django templates, sessions and the ORM with separate accounts, scheduling and dashboard apps. I considered a separate frontend and API. The workflows mostly use forms, tables and transactions, so a single service kept deployment and permission checks simpler.

## 2. Configure email accounts before the first migration

I chose a custom user model with a unique email and explicit clinic roles. I considered keeping Django's username login with clinic roles in a separate profile. Starting with the email-based model avoided changing foreign keys and migrating an established user table later.

## 3. Keep the slot and booking in the same row

I chose a nullable patient on an available appointment row. The alternative was a separate slot and booking table. The stable ID meets the brief and keeps archiving and audit history tied to the original slot. Archived unbooked slots release capacity. Archived active bookings still hold it, because hiding a booking does not cancel it.

## 4. Serialize provider capacity checks

I chose one shared overlap check inside a transaction. PostgreSQL writers lock provider rows in primary-key order before modifying affected appointments. SQLite uses an immediate write transaction. A form-only check could let two requests both see a free slot before either writes. Local PostgreSQL tests cover competing bookings and competing overlapping slots.

## 5. Separate visibility from authority to make changes

The early care-team planning draft included visit status actions for supporting providers. I reversed that plan during permission review. The implemented rule gives supporters scoped visibility and author-owned notes, while the scheduling provider can perform permitted visit transitions and front desk manages confirmations, cancellations and reassignment. Reassigning to an existing supporter requires explicitly removing the supporting assignment first, so each change is visible in the timeline.

## 6. Record audit events in the same transaction

I chose to write a separate event alongside each audited change. I considered reconstructing history from current status or writing events after a successful commit. Neither reliably preserves both the actor and the previous state. Atomic writes keep the record and event consistent. Note events preserve author and time information while the note row stores the current text.

## 7. Keep the list and calendar scoped on the server

I chose validated GET filters, deterministic sorting and 20-row pages for the appointment table. I rejected loading the entire clinic schedule into the browser. The calendar uses a bounded, read-only feed that reuses the same permission scopes. Drag-and-drop would add another write path to validate and audit.

## 8. Reuse availability rules for bulk generation and CSV

I chose to generate complete slots from shared time blocks for selected weekdays, with a transaction that skips expected collisions and rolls back unexpected errors. I considered separate commits per slot. A single batch provides a clear result and uses the same provider lock. The daily CSV contains scheduling fields and the patient name, so it can omit contacts and visit notes.

## 9. Calculate alerts when staff open the app

I chose a shared query for the alert list and badge, with a dismissal timestamp per front-desk user. A task queue and scheduled notifications would add a service for a requirement that needs a page and a count. The timestamp lets an early dismissal expire exactly at the final-hour threshold.

## 10. Count no-shows among the relevant outcomes

I chose `NO_SHOW / (NO_SHOW + CHECKED_IN + COMPLETED)` by scheduled week. Dividing by every booking would dilute the rate with pending requests and cancellations. Archived outcomes stay in the weekly history. Daily operational counts exclude archived bookings, and current check-ins count distinct patients.

## 11. Use SQLite locally and PostgreSQL for deployment

SQLite simplifies local setup. PostgreSQL on Supabase gives the hosted service persistent data and provider row locks. I avoided putting a SQLite database on Render's ephemeral filesystem. Migrations and the demo seed run explicitly from a workstation. Gunicorn checks for unapplied migrations before listening, and deploys can use the same existing synthetic records.

## 12. Build the workflows before polishing the interface

I chose to finish forms, permissions, booking rules and the table before adding charts, calendar views and the blue-and-white theme. Starting with an elaborate dashboard would have delayed the workflows that the reviewer needs to test. The later sidebar uses Bootstrap's offcanvas instead of a separate mobile navigation implementation.

## 13. Change clinic time from UTC to IST

The earlier deployment displayed UTC. After the developer asked for clinic time in India, commit `7f548c3` changed form input, calendar display and report boundaries to Asia/Kolkata. I kept the existing UTC instants so the change in display timezone did not move appointments.
