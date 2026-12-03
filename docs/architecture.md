# Architecture

Answer each of these, in your own words, once the system has taken real shape.

- What are the moving pieces, and how do they talk to each other?
- Where does each piece run?
- What is the request path for one representative user action, end to end?
- What did you decide *not* to build, and why?

## Django and accounts

`config` wires Django settings, middleware and the admin URL. `accounts` defines the user model and the admin forms for managing clinic accounts. The development server and SQLite database both run on the developer's machine. Django stores password hashes and handles login sessions with its built-in authentication backend.

When a technical administrator creates a provider account from `/admin/`, Django checks the session and CSRF token, then validates the email, role and password in the account creation form. The form hashes the password. The model normalizes the email and saves the user to SQLite, which checks email uniqueness and role validity. The admin redirects to the new user's change page.

## Clinic sign-in and dashboard access

A browser requests `/accounts/login/` and submits the email, password and CSRF token. Django's `LoginView` passes those credentials to its authentication backend, which looks up the normalized email through `accounts.User` and checks the password hash and active status. On success, Django creates the authenticated session and sends a session cookie. Later requests use that cookie to look up the signed-in account.

By default, sign-in redirects through `/`, where the account role selects the front-desk or provider dashboard. Django preserves a same-site `next` destination when returning users to the page they requested. Each protected view checks the role independently. An anonymous visitor is sent to sign-in, while an authenticated visitor without the allowed role receives HTTP 403. Django admin access still relies on the staff and superuser flags.

Both dashboards extend the shared Bootstrap template. Its sign-out button submits a CSRF-protected POST to Django's `LogoutView`, which clears the session and returns the browser to sign-in. Bootstrap CSS is loaded from a pinned CDN URL with an integrity hash. The clinic's core forms use ordinary HTML submissions.

## Patient records and provider directory

The `scheduling` app owns patient records. Front-desk staff open the patient list from the shared navigation. A search submits `q` in a GET request, and Django filters patient names and phone numbers with the ORM before rendering the list. The provider directory reads the existing accounts whose role is `PROVIDER` and shows each account's active status.

When front-desk staff add or edit a patient, the view checks the account role, and Django's CSRF middleware checks the POST token. `PatientForm` validates the required name and phone, length limits and optional email. Invalid submissions show field errors. Successful submissions redirect to the saved patient's detail page. An anonymous request redirects to sign-in, and a provider request receives HTTP 403 before any record lookup. The technical admin can manage records through Django admin. Patient deletion is disabled there, and provider accounts are denied access to the patient admin even if they have admin permissions.

`manage.py seed_demo` creates synthetic records with fixed `example.com` addresses. Set a demo-only `CLINIC_DEMO_PASSWORD` environment variable before running the command. The first successful run creates the schedule, including care-team assignments and visit notes, through the same services used by the browser. All of this runs in one transaction. Reruns preserve passwords, edited patient fields and schedule edits. The command recognizes the original demo addresses and updates those rows in place when applying the Indian demo identities.

## Provider availability

An availability slot is an `Appointment` with status `AVAILABLE` and an empty patient field. Front-desk staff can manage any provider's availability. Providers can manage their own slots. The availability routes check the account role, scope all reads to the allowed slots and use CSRF-protected POST requests for writes. The write service checks ownership and provider role again. Booked rows have a separate list and detail page.

When a user saves a slot, the form parses the start in India Standard Time (Asia/Kolkata) and requires a positive duration. Inside a transaction, the service checks the selected provider's calendar and saves the row if the range is free. Two slots overlap when the existing slot starts before the proposed end and ends after the proposed start. Strict comparisons let an appointment begin exactly when the previous one ends. Edits exclude the current slot from the check. An archived unbooked slot can be edited, but must pass the same overlap check on restore.

Booking, reassignment and availability writes share the provider lock and overlap check. A move between providers takes both locks in primary-key order before re-reading the appointment. SQLite uses an immediate write transaction to serialize writes at the database level. On disposable PostgreSQL 18.2, independent connections raced to book the same slot and to insert overlapping slots. In each case one write succeeded and the other was rejected by the service.

## Booking, lifecycle and audit

Front desk opens an available slot, selects a patient and submits a CSRF-protected POST. The booking service starts a transaction, locks the provider and re-reads the appointment, then checks that the row is still available and unarchived. It checks the provider's schedule, updates that row to `REQUESTED` and writes a status-change event before committing. A simultaneous request must re-read the row before writing and receives an already-booked error if the first request won.

The status service checks the current state against a transition table. Front desk can confirm or cancel, and both front desk and the scheduling provider can check in, complete and mark no-show in the allowed states. Cancellation requires a reason, no-show requires the current time to be strictly after the scheduled start, and the three terminal statuses have no outgoing transitions. The backend checks the action's role. For provider requests, it only locks a row that the provider schedules.

Front desk may reassign a non-archived `REQUESTED` or `CONFIRMED` row. Reassignment locks both providers in primary-key order, checks the destination's calendar and updates the provider on the same row. Archiving only changes visibility. Active booked appointments continue to reserve their time, and restoring one checks its range again. Restoring a terminal row makes its history visible without reserving capacity. Authorized status changes can still be recorded on archived bookings.

Booking, status changes, reassignment and archive toggles create events in the same transaction as the appointment update. The event includes the acting user and old and new values. A failed event write rolls back the appointment change. Events have no edit or delete views and no Django admin registration. The appointment detail loads the audit timeline after checking appointment visibility.

## Supporting providers and visit notes

Front desk can add or remove supporting providers on booked appointments. The service locks the appointment using the existing provider-first strategy, validates the assignment, and saves the assignment change and its event in one transaction. If the destination of a reassignment already supports the appointment, front desk must remove that assignment first. The schedule collision check still considers the scheduling provider's capacity.

For list and detail requests, a provider can see a booking if they schedule it or if a supporting assignment exists. The existence check keeps one result per appointment. The status routes use the scheduling-provider scope, so the expanded read query grants no scheduling actions.

Either currently assigned provider can write a note on a non-archived booking. Front desk can read visit notes. A provider can edit only their own notes while they still have access and the booking remains unarchived. Archiving leaves notes visible to authorized readers and freezes note writes until restoration. Removing a supporter preserves all prior notes and events. The former supporter loses access unless they have a separate scheduling assignment or are added back.

Note writes recheck access after locking the appointment and save an audit event in the same transaction. The note text stays in the note table. Events carry the note identifier, author and timestamps. The appointment detail prefetches supporting assignments and notes with their users. Notes appear in creation order.

## Appointment search and pagination

The appointment list starts with the authorized booked-appointment QuerySet. For a provider, a `Q` expression combines their own scheduling assignment with an `Exists` check for a supporting assignment. The existence check avoids duplicating appointment rows. The same scope and archive tab limit both the scheduling-provider dropdown and the results. The list is a read path and uses the existing scheduling permissions for mutations.

Search and filters are GET parameters. A Django form validates provider IDs, statuses, dates and sort options. Invalid filters display errors and suppress the results until corrected. The database applies case-insensitive patient-name matching and timestamp comparisons. Start and end dates are local dates in the configured application timezone. The range runs from the first day's midnight up to the midnight after the last day, so the full last day is included even if its length changes with daylight saving time.

The view chooses ordering from a whitelist and uses the primary key to break ties. Django's paginator counts the filtered rows and fetches up to 20 at a time. `select_related()` joins the patient and scheduling provider in the same page query. Pagination links keep the current filters. Applying the form starts a new request without a page number.

## Bulk availability and daily export

Front desk submits the bulk form as a CSRF-protected POST. The form applies the entered same-day blocks to each selected weekday in the inclusive range, advances by the chosen slot duration and omits any leftover time shorter than a full slot. It accepts up to 93 calendar days and 500 candidate slots. Django checks local wall times for ambiguity and gaps. A candidate that crosses a clock change and would have a different elapsed duration also invalidates the request.

The scheduling service locks the provider once and runs the shared overlap check for each candidate. A conflict is returned as a skipped slot and the service continues. An unexpected write failure rolls back the entire batch. Results are rendered after the transaction commits. Archived active bookings keep their reserved time during the batch.

The CSV view checks the front-desk role before reading appointments. The chosen local date uses the same midnight bounds as the appointment list. The export includes all non-archived rows that start on that day, including availability and booked outcomes. An optional provider filter narrows the result. The CSV contains patient names and omits contact details and visit notes. Python's CSV writer quotes fields, and spreadsheet formula-like name values receive a leading apostrophe. The response is a UTF-8 download with a no-store cache directive.

## Read-only audit timeline

Authorized users, including assigned supporters, can read the timeline from the appointment detail page. The view uses the same permission check for archived and non-archived detail pages. Events sort by timestamp and then primary key. The view joins actors in the event query and loads users referenced by event payloads in one additional query. If a historical provider record is gone, the stored ID still appears. Note events show the author and note identifier alongside the event time.

## Unconfirmed appointment alerts

The front-desk alert page and navigation badge use the same QuerySet. It selects `REQUESTED` appointments with a future start at most 24 hours away. The alert page uses its row count for the badge. On other pages the badge runs a count only when rendered. Alerts are computed per request, so time and status changes take effect on the next page load.

Each front-desk user can dismiss an alert with a CSRF-protected POST. The service locks the appointment and rechecks alert eligibility before storing the dismissal. An early dismissal hides an alert until its final hour begins. A dismissal at or after the one-hour threshold hides it through the start. Dismissals are per user. Archived requests still appear while eligible and are labeled Archived. This keeps the unconfirmed reminder visible without putting the appointment back into the active schedule.

## Dashboard analytics

The dashboard starts with the authorized booked-appointment QuerySet. Front desk sees clinic totals, and providers see appointments they schedule or support. An existence check for supporting assignments keeps each appointment at one row. The database uses filtered counts for KPI values and groups by provider, status and scheduled week for the charts. The checked-in KPI counts distinct patients.

Today and week boundaries follow the application timezone. Weeks begin on Monday. The eight-week series includes the current partial week and the previous seven. Today counts all unarchived booked rows scheduled today. Current check-ins and upcoming confirmed appointments also use unarchived bookings. Upcoming means a start strictly after now. Current-week breakdowns count all booked statuses by scheduled date, including archives, and the no-show KPI includes archived outcomes. Available slots are outside the dashboard's booked scope.

The weekly rate is `NO_SHOW / (NO_SHOW + CHECKED_IN + COMPLETED) × 100`, grouped by scheduled week. Archived outcomes remain in that calculation. A week with no eligible outcomes is JSON `null` and displays as No data. Django's `json_script` safely sends aggregate values to Chart.js. The same values are available as dashboard lists and a table.

## Schedule calendar

FullCalendar loads day, week and month views from a read-only endpoint. The endpoint combines the existing availability and booked-appointment scopes. Providers see their own available slots and the bookings they schedule or support. Front desk sees the clinic schedule. Archive exclusion and provider selection apply to the scoped query.

Calendar requests carry a start and exclusive end, with at most 45 days per request. The database includes events that overlap the range and excludes events just touching an edge. The feed returns event ID, title, local start and end with offsets, colour and an existing authorized detail link. Patient contacts, notes and audit details stay on their own pages. The calendar uses the configured timezone, with the Luxon adapter when a named zone is needed. Existing appointment and availability tables remain available from the same navigation.

The clinic uses IST (UTC+05:30) for human-readable dates, filters, calendar times, reporting boundaries and CSV exports. Django continues to store the same UTC instants. Calendar timestamps keep their ISO offset and the calendar renders 24-hour clock labels.

## Runtime and release state

Locally, the browser loads Django-rendered pages, Django serves the same-origin calendar feed, and SQLite stores users, bookings, notes, events and dismissals. Chart.js and FullCalendar are pinned browser dependencies loaded through a CDN. Both runtimes serve the frontend through Django. Production uses the WSGI entry point in `config/wsgi.py`.

The deployment sends HTTPS browser requests through Render's reverse proxy to Gunicorn and Django. Django uses PostgreSQL through the Supabase session pooler. WhiteNoise serves the hashed assets generated at build time. The workstation applies migrations and runs the synthetic seed deliberately. The start script checks the database migration state before listening. See the [hosting walkthrough](deployment.md), [release checklist](plan.md) and [current verification status](../SUBMISSION.md).

This release stays within the ten assignment goals. Patient self-service, automated reminders, recurring treatment appointments, waitlists, billing and equipment scheduling remain stretch ideas. Bulk recurrence creates availability only.

## Shared clinic interface

The base template renders a role-specific sidebar with a Bootstrap offcanvas on narrow screens. The sidebar highlights the current section, shows the user's name when present and keeps sign-out as a CSRF-protected form. Views continue to enforce access to pages and records independently of navigation visibility.

Static asset discovery finds `clinic/theme.css` in the scheduling app. It defines the shared palette, table and form styles, and appointment status badges. Chart.js reads the palette for the status chart. FullCalendar uses its existing event color field and legend to apply the matching badge colors. Archived bookings show their stored lifecycle status alongside a separate archive badge. The alert view uses the existing final-hour threshold to label eligible alerts.
