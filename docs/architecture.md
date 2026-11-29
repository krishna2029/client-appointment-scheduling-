# Architecture

Answer each of these, in your own words, once the system has taken real shape.

- What are the moving pieces, and how do they talk to each other?
- Where does each piece run?
- What is the request path for one representative user action, end to end?
- What did you decide *not* to build, and why?

## Django and accounts

`config` wires Django settings, middleware and the admin URL. `accounts` defines the user model and the admin forms for managing clinic accounts. The development server and SQLite database both run on the developer's machine. Django stores password hashes and handles login sessions with its built-in authentication backend.

When a technical administrator creates a provider account from `/admin/`, Django checks the session and CSRF token, then validates the email, role and password in the account creation form. The form hashes the password. The model normalizes the email and saves the user to SQLite, which checks email uniqueness and role validity. The admin redirects to the new user's change page.

Clinic staff will sign in through the clinic-facing login page in the next slice. Django's staff and superuser flags control admin access. Clinic views will use the account role and, for provider actions, the user's relationship to the appointment.
