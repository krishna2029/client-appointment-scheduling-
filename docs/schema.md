# Schema

Answer each of these, in your own words.

- Table by table: what columns and types does each one have?
- Which relationships are one-to-many, and which are many-to-many?
- Which constraints are enforced by the database, and which by application code — and why did you draw the line there?
- What did you deliberately denormalise?
- What would break first if this had 100x the data?

## Accounts foundation

`accounts_user` is the configured Django user table. Its columns come from `accounts.0001_initial`.

| Columns | Django field type |
|---|---|
| `id` | `BigAutoField`, primary key |
| `email` | `EmailField(254)`, required and unique |
| `role` | `CharField(10)` |
| `password` | `CharField(128)`, encoded password hash or Django's unusable-password marker |
| `first_name`, `last_name` | `CharField(150)`, optional |
| `is_active`, `is_staff`, `is_superuser` | `BooleanField` |
| `date_joined`, `last_login` | `DateTimeField`, with nullable `last_login` |

SQLite enforces email uniqueness and the role check. Every ordinary account must have `FRONT_DESK` or `PROVIDER`. A technical superuser may have an empty role. The app validates email format and lowercases addresses on standard save and sign-in paths. Email uniqueness compares stored values. Bulk writes that bypass `save()` would need to normalize addresses explicitly.

Django's `accounts_user_groups` and `accounts_user_user_permissions` join tables represent many-to-many relationships to `auth_group` and `auth_permission`. Django admin's log entries reference the acting user. These framework tables support administrative permissions and logging. Clinic permissions will use `role` and appointment relationships. The unique email index supports the sign-in lookup, and this slice adds no denormalized data.
