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
