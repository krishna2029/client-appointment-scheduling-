# AI prompts

The prompts you actually used, in the order you used them, grouped by what you were trying to achieve. For each significant one: what you asked, what you got back, and what you had to correct.

Include at least one prompt that produced something wrong, and what you did about it.

If you did not use AI at all, say so here, and describe your process instead.

## <What you were trying to achieve>

### Prompt

### What you got

### What you corrected

## Inspect and approve the Django foundation

### Prompt

> You are continuing an existing Clinic Appointment Scheduling System project that was previously planned in ChatGPT and initialized using Antigravity.
>
> Read the following files completely before making any changes:
>
> - AGENTS.md
> - PROJECT_CONTEXT.md
> - PROGRESS.md
> - README.md
> - Existing documentation inside docs/
>
> Understand the approved project scope, architecture, database schema, role permissions, business rules and implementation roadmap.
>
> First, inspect the existing repository, virtual environment, installed dependencies, Django configuration, application structure, Git history and database migration state.
>
> Identify what has already been implemented and compare it against PROGRESS.md.
>
> Do not recreate the environment, overwrite existing work or run migrations unnecessarily.
>
> Explain your findings, identify any discrepancies and propose the implementation plan for our next task: creating the custom Django User model with email-based authentication and role management.
>
> Do not modify any code until I approve your proposed plan.
>
> Throughout development, follow AGENTS.md and keep PROGRESS.md updated after every completed task.

After sharing the Notion project home, the developer approved the proposed slice with `i approve`.

### What you got

Codex verified the virtual environment and found the checkout contained assignment documentation but no Django project scaffold or database. After approval, it created the Django project and the custom email-login account model.

### What you corrected

The first implementation tried to access the user manager through a model instance, which Django rejects. The account tests caught the error, and Codex switched the save path to the manager class's normalization method. Codex also fixed the admin tests to submit the login form's redirect field and expect Django's add-user redirect to the change page.

## Add clinic authentication and role-based access

### Prompt

> Proceed with Task 3: Authentication and Role-Based Access Control.
>
> The previous implementation slice successfully created the Django foundation, custom email-based User model, initial migrations and four passing accounts tests.
>
> Before implementation, inspect the existing code and verify that the previous slice has been reviewed and committed.
>
> Implement the following:
>
> 1. A shared base HTML template using Bootstrap 5.
> 2. A simple, responsive email/password login page.
> 3. Login and logout functionality using Django's built-in authentication and session management.
> 4. Role-based redirects after successful authentication.
> 5. Create the dashboard app if it does not already exist.
> 6. Separate protected placeholder dashboards for FRONT_DESK and PROVIDER users.
> 7. Reusable server-side role authorization checks.
> 8. Proper handling of invalid credentials, unauthenticated requests and unauthorized role access.
> 9. CSRF protection and secure POST-based logout.
> 10. Automated tests covering valid login, invalid credentials, role-based redirects, logout, anonymous access and forbidden cross-role access.
>
> Constraints:
>
> - Reuse the existing custom User model.
> - Do not modify the database schema unless strictly necessary.
> - Prefer built-in Django authentication views and utilities.
> - Do not implement custom JWT authentication.
> - Do not provide public user registration.
> - Do not implement patient management, appointments or actual dashboard analytics yet.
> - Do not introduce unnecessary dependencies or abstractions.
> - Keep the implementation simple enough for a beginner to understand.
> - Do not commit automatically.
>
> After implementation:
>
> - Run all existing and new tests.
> - Verify both role workflows.
> - Update PROGRESS.md and relevant starter documentation.
> - Record actual AI prompts and corrections.
> - Explain each file created or modified, how authentication works internally, and how server-side authorization is enforced.
> - Report any remaining limitations.
>
> Stop after completing this implementation slice.

### What you got

Codex verified the reviewed foundation commit and added the clinic sign-in and sign-out flow, a role check for protected views, a shared Bootstrap template, and dashboards for front-desk and provider accounts.

### What you corrected

No corrections were needed after the implementation. The first full test run passed all 12 tests.

## Add patient records and a provider directory

### Prompt

> Task 3 has been completed with 12 passing automated tests. Verify the current Git state and previous implementation before making changes.
>
> **Implementation requirements:**
>
> 1. Create the scheduling Django app if it does not already exist.
> 2. Register it in Django settings.
> 3. Create the Patient model with the following fields:
>    - id: primary key
>    - name: CharField, maximum length 150, required
>    - phone: CharField, maximum length 30, required
>    - email: EmailField, optional
>    - created_at: automatically populated timestamp
>    - updated_at: automatically updated timestamp
> 4. Register the Patient model in Django Admin.
> 5. Generate, review and apply the required database migration.
> 6. Implement front-desk-only patient management:
>    - Patient list
>    - Patient creation
>    - Patient detail
>    - Patient editing
>    - Search by patient name or phone
> 7. Create a simple provider listing using the existing custom User model filtered by the PROVIDER role.
> 8. Add appropriate navigation links to the shared base template.
> 9. Create an idempotent Django management command to seed synthetic demo data, including a front-desk account, multiple providers and patients. Do not hardcode production secrets.
> 10. Write automated tests for patient creation, editing, validation, search and server-side permission enforcement.
>
> **Constraints:**
>
> - Reuse the existing role authorization helpers.
> - Do not create a separate Provider or Doctor model.
> - Do not implement patient authentication or public registration.
> - Do not implement patient deletion.
> - Do not allow providers unrestricted access to patient records.
> - Do not implement appointment or availability functionality yet.
> - Reuse the existing Bootstrap layout.
> - Avoid unnecessary dependencies and abstractions.
> - Use synthetic patient information only.
> - Do not commit or push automatically.
>
> **After implementation:**
>
> - Run all existing and new tests.
> - Verify migration consistency.
> - Update PROGRESS.md and relevant project documentation.
> - Record the actual AI prompts and any corrections.
> - Explain all files created or modified, the database changes, request flows and permission checks.
> - Report remaining limitations and actual implementation time.
>
> Stop after completing Task 4.

### What you got

Codex verified the Task 3 commit and implemented the patient model and migration, front-desk patient workflows, a provider directory and a synthetic data command. It added tests for form validation, search, access controls, admin protections and seed reruns.

### What you corrected

The migration checks and all 23 tests passed on the first full run. No test-driven corrections were required in this slice.

## Build provider availability slot management

### Prompt

> Proceed with Task 5 — Provider Availability Slot Management.
>
> Read AGENTS.md, PROJECT_CONTEXT.md, PROGRESS.md, README.md and relevant project documentation.
>
> Task 4 has been completed with 23 passing tests. Inspect the current repository and verify the previous changes have been reviewed and committed before proceeding.
>
> ## Implementation requirements
>
> 1. Create the Appointment model in the existing scheduling app according to the approved schema:
>    - provider: ForeignKey to the custom User model
>    - patient: nullable ForeignKey to Patient
>    - starts_at: timezone-aware DateTimeField
>    - duration_minutes: PositiveIntegerField
>    - status: AVAILABLE, REQUESTED, CONFIRMED, CHECKED_IN, COMPLETED, NO_SHOW, CANCELLED
>    - is_archived: BooleanField
>    - cancellation_reason: optional TextField
>    - created_at and updated_at timestamps
> 2. Add appropriate database constraints, foreign-key deletion protection and indexes as specified in the approved schema.
> 3. Implement reusable time-range overlap validation. Reject overlapping active slots for the same provider. Allow adjacent slots and simultaneous availability for different providers.
> 4. Implement a transaction-aware scheduling service that can be reused in later tasks. Respect SQLite's concurrency limitations and prepare the design for PostgreSQL without claiming that SQLite provides row-level locking.
> 5. Implement availability slot management:
>    - List available slots.
>    - Create a slot.
>    - View slot details.
>    - Edit an unbooked slot.
>    - Archive and restore slots.
>    - Revalidate collisions when restoring slots.
> 6. Enforce server-side permissions:
>    - Front desk can create and manage availability for any provider.
>    - Providers can create and manage their own unbooked availability only.
>    - Providers must not create or modify slots belonging to other providers.
>    - Only users with the PROVIDER role can be assigned as the scheduling provider.
> 7. Use AVAILABLE as the initial status and leave patient unassigned.
> 8. Archived availability must be excluded from the active schedule but remain stored in the database. Ensure the design will preserve booked appointment history and will not allow archiving an active booked appointment to bypass collision protection in later tasks.
> 9. Add navigation links and simple Bootstrap templates consistent with the existing interface.
> 10. Generate, review and apply the migration.
>
> ## Automated tests
>
> Cover:
>
> - Successful slot creation by both roles.
> - Unauthorized cross-provider creation and modification.
> - Invalid provider selection.
> - Invalid duration and date/time inputs.
> - Overlapping slot rejection.
> - Adjacent slots allowed.
> - Identical time slots for different providers allowed.
> - Editing unbooked slots.
> - Rejecting schedule edits for booked appointments.
> - Archive and restore behavior.
> - Restore collision rejection.
> - Anonymous access and CSRF enforcement.
>
> ## Constraints
>
> - Do not implement patient booking or appointment status transitions yet.
> - Do not create a separate AvailabilitySlot model.
> - Do not implement bulk availability generation or calendar integration yet.
> - Do not implement dashboard analytics.
> - Do not introduce unnecessary dependencies.
> - Reuse existing authentication and authorization helpers.
> - Do not commit or push automatically.
>
> ## After implementation
>
> Run the complete test suite and Django migration consistency checks. Update PROGRESS.md and the relevant starter documentation. Record actual AI prompts and corrections.
>
> Explain the Appointment model, overlap detection algorithm, transaction handling, permission checks and each significant implementation decision in beginner-friendly language.
>
> Report test results, actual implementation time and remaining limitations.
>
> Stop after completing Task 5.

### What you got

Codex verified the Task 4 commit, added the appointment model and migration, and implemented availability forms, routes and templates. The service checks provider scope and reserves time for active bookings even when they are archived. The test suite exercises both clinic roles, invalid inputs, collisions, protected booked rows, archive and restore, CSRF and database constraints.

### What you corrected

The first complete suite passed all 39 tests. No test-driven corrections were needed. The separate file-backed SQLite check also passed.
