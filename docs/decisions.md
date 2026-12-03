# Decisions

Log the decisions that actually shaped this codebase — the ones where a real alternative existed and
you picked one. At least five entries. For each: what you chose, what you rejected, and why. At least
one entry must be a decision you later reversed — say what changed your mind. It can be any entry
below, not necessarily the last one; add a **Later reversed:** line to whichever one it is.

## Decision 1

- **Chose** a custom `AbstractUser` with unique email and explicit clinic roles in the first migration.
- **Rejected** keeping Django's username-based user and storing the clinic role in a separate profile.
- **Why** Email is the required sign-in identifier, and one model stores the email and role together. Extending `AbstractUser` retains Django's password handling, sessions and admin support. A clinic role grants no admin privileges by itself.

## Decision 2

- **Chose** lowercase email storage and the same normalization during authentication.
- **Rejected** exact-case sign-in with distinct accounts for addresses that differ only in capitalization.
- **Why** Staff can type their email in any case. Standard saves store the same value for each spelling, so a database uniqueness check also handles competing account creations.

## Decision 3

- **Chose** Django's built-in login and logout views, with a reusable check against the existing account role on each protected clinic view.
- **Rejected** custom authentication code and duplicating the clinic roles in Django groups.
- **Why** Django handles passwords, sessions, CSRF and safe redirects. The role field supplies the two clinic roles, and each protected view states which roles it allows. The same rule applies whether staff use a link or enter a URL directly.

## Decision 4

- **Chose** to keep the provider directory on the existing accounts table and restrict both clinic directories to front-desk staff.
- **Rejected** creating a separate provider profile solely to populate the directory.
- **Why** The user account already has a name, email, active status and role. A second record would duplicate information and require extra synchronization. Provider access to patient data can be scoped to appointment assignments when those exist.

## Decision 5

- **Chose** to seed synthetic accounts with a password supplied through the environment and match seeded records by their fixed demo email addresses.
- **Rejected** embedding a default password in the seed command or overwriting existing rows on each run.
- **Why** The deployment operator chooses the password when seeding. Reruns preserve existing credentials and patient edits. The submission separately gives reviewers the disposable password for the hosted synthetic accounts. The database credentials and Django signing key stay in the environment.

## Decision 6

- **Chose** one appointment row for availability and eventual booking, with one transaction-aware service checking provider capacity.
- **Rejected** a separate slot table or an end timestamp copied into each row.
- **Why** The slot keeps its ID and history after booking. Computing the end from start and duration removes a field that could get out of sync. A single check can be reused for edits, restores and future booking operations.

## Decision 7

- **Chose** to reserve time for non-archived `AVAILABLE` slots and for `REQUESTED`, `CONFIRMED` and `CHECKED_IN` bookings, including archived ones. Terminal `COMPLETED`, `NO_SHOW` and `CANCELLED` rows retain history and release capacity.
- **Rejected** excluding every archived row from collision checks.
- **Why** Archiving an unbooked slot frees its time. A booked slot still in progress or waiting for a visit must hold its time even if staff later archive the record. Restore checks capacity again before an unbooked slot becomes active.

## Decision 8

- **Chose** reassignment only for non-archived `REQUESTED` and `CONFIRMED` appointments. Check-in marks the point at which the original provider assignment must be preserved.
- **Considered** allowing reassignment throughout the lifecycle, including while checked in.
- **Why** A provider change before check-in is a scheduling operation. Keeping the provider fixed from check-in onward preserves who was responsible for the visit. The destination provider's range must be free before the move.

## Decision 9

- **Chose** to save each audit event in the same transaction as its appointment change.
- **Considered** writing events after the update had committed.
- **Why** If saving either row fails, both changes roll back. The event always describes a committed appointment change, and the appointment cannot be changed through these services without its event.

## Decision 10

- **Chose** to require front desk to explicitly remove a supporting assignment before reassigning the appointment to that provider.
- **Considered** silently removing the supporting assignment as part of reassignment.
- **Why** The change of responsibilities is visible and both actions have their own audit event. The service checks this rule inside the transaction.

## Decision 11

- **Chose** to make archived notes read-only and require current appointment access for editing an authored note. Note-edit events retain metadata such as the author and update time.
- **Considered** keeping note-edit access after removal from the care team and copying each prior note body into the timeline.
- **Why** Access follows the current care team, while the note and its authorship remain visible to authorized readers. The event records that text was edited and when, while the current text stays in one place.

## Decision 12

- **Chose** a validated GET form, database filtering, and 20-row pages. Provider options come from the results the user could see on the selected archive tab before applying search filters.
- **Considered** filtering in the browser or silently ignoring invalid filters.
- **Why** An authorized database count and a limited page keep patients outside the user's scope out of both the total and the response. Field errors explain invalid links, and bookmarks preserve valid filters.

## Decision 13

- **Chose** to compare timestamps against timezone-aware midnight boundaries and to sort with a fixed list of columns and expressions.
- **Considered** converting every database timestamp to a date during filtering and passing the requested order directly to the database.
- **Why** The midnight bounds include the entire last local day and keep the timestamp column available for existing indexes. The fixed ordering and primary-key tie-breaker give predictable page boundaries.

## Decision 14

- **Chose** one batch transaction with a provider lock, a 93-day range limit and a 500-candidate limit. The same list of blocks applies to each selected weekday.
- **Considered** a separate transaction for each slot and a separate editor for every weekday.
- **Why** A bounded single transaction lets valid slots succeed alongside reported collisions, while a database failure rolls back the batch. Shared blocks keep the form small. Staff can submit another batch when a weekday has different hours.

## Decision 15

- **Chose** a one-day CSV with scheduling fields and patient name, escaped text cells and no patient contact details.
- **Considered** exporting the full patient record and appointment notes.
- **Why** The schedule is enough for daily coordination. Limiting fields reduces exposure to sensitive information, and escaping formula-like text reduces the risk of spreadsheet interpretation. [OWASP CSV guidance](https://wstg.owasp.org/latest/11-Injection/20-CSV_Injection/)

## Decision 16

- **Chose** to display existing audit events on the scoped appointment detail page with no audit-specific routes.
- **Considered** adding a separate history page and copying provider labels into old event rows.
- **Why** The detail page already applies the care-team visibility rules. Rendering existing payloads preserves the original event data. The timeline shows a provider's stored ID if their user record is gone.

## Decision 17

- **Chose** one timestamped dismissal per appointment and front-desk user. An early dismissal expires when the final hour begins. A final-hour dismissal lasts through the start.
- **Considered** sharing one dismissal across all front-desk users and keeping final-hour alerts visible after a second dismissal.
- **Why** Each user's dismissal is independent, and the timestamp captures the exact boundary without extra alert state or a background job. Archived requests still alert because archive controls schedule visibility and leaves the request unconfirmed.

## Decision 18

- **Chose** to report operational KPIs from the active schedule and scheduled-week outcomes from the full booking history. Weeks start Monday and the series includes this week plus the previous seven.
- **Considered** using a rolling 56-day window and filtering archived records out of every metric.
- **Why** Calendar weeks match how staff read their schedules. Preserving archived outcomes keeps historical rates stable when a booking is archived. Counting distinct checked-in patients keeps a patient with two simultaneous check-ins from inflating that headline number.

## Decision 19

- **Chose** a read-only calendar feed with the same role scopes as the tables and a 45-day request cap.
- **Considered** preloading the entire schedule and enabling drag-and-drop changes.
- **Why** The cap fits a six-week month grid. Fetching only overlapping events reduces exposed data and keeps the existing server-side scheduling and audit workflow in charge of changes. Events link to the existing detail pages.

## Decision 20

- **Chose in the early planning draft** to allow scheduling and supporting providers to perform visit status changes on their assigned appointments.
- **Later reversed** after reviewing the care-team permissions. Status changes belong to front desk or the scheduling provider, depending on the transition. A supporting assignment grants appointment visibility and permission to write and edit one's own notes.
- **Why** Helping with a visit does not transfer responsibility for its lifecycle. The implementation keeps the read and mutation query scopes separate. Direct supporting-provider POSTs are denied in the tests.

## Decision 21

- **Chose** Render Free for the single Django service, a Supabase IPv4 session pooler for PostgreSQL, and WhiteNoise for collected static files.
- **Considered** separate frontend hosting and performing database writes during every Render deploy.
- **Why** One web service keeps templates, auth and static files on the same origin. The workstation applies migrations explicitly before deployment and seeds only when requested. Gunicorn startup checks for unapplied migrations. Psycopg already parses the pooler URI, so there is no separate parser dependency.

## Decision 22

- **Chose** to build demo appointments with the existing slot, booking, status, care-team and note services. The third reserved provider account is created in the same transaction and marks the schedule as initialized.
- **Considered** recreating a rolling demo schedule every time the service starts and copying historical event records directly.
- **Why** Reruns preserve credentials and reviewer edits, and the audit events record operations that actually occurred. The dates in older demo appointments describe when visits were scheduled. Event times describe when the seed committed those actions. Time-sensitive alerts age out normally.

## Decision 23

- **Chose** a shared stylesheet, small Django template partials and Bootstrap's responsive offcanvas for clinic navigation.
- **Considered** building a separate mobile navigation component and maintaining page-specific styles.
- **Why** One set of styles applies to both roles, and Bootstrap handles mobile opening, closing and keyboard focus. Appointment labels stay visible alongside their colors, including in the calendar and when a record is archived. The existing page requests, form submissions and permissions still drive the workflows.

## Decision 24

- **Chose** Indian names and matching reserved `example.com` addresses for the synthetic patients and providers.
- **Considered** reseeding with additional accounts and generating a new schedule for them.
- **Why** Updating the recognized synthetic rows by their original addresses keeps appointments, notes, passwords and audit history attached to the same records. The seed stops if both addresses already exist, since it cannot safely choose which record to keep.
