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

- **Chose:**
- **Rejected:**
- **Why:**

## Decision 5

- **Chose:**
- **Rejected:**
- **Why:**
