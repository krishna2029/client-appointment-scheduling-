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
