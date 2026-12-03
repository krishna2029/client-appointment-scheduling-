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

SQLite and PostgreSQL enforce email uniqueness and the role check. Every ordinary account must have `FRONT_DESK` or `PROVIDER`. A technical superuser may have an empty role. The app validates email format and lowercases addresses on standard save and sign-in paths. Email uniqueness compares stored values. Bulk writes that bypass `save()` would need to normalize addresses explicitly.

Django's `accounts_user_groups` and `accounts_user_user_permissions` join tables represent many-to-many relationships to `auth_group` and `auth_permission`. Django admin's log entries reference the acting user. These framework tables support administrative permissions and logging. Clinic permissions use `role` and appointment relationships. The unique email index supports the sign-in lookup.

## Patient records

`scheduling.0001_initial` creates `scheduling_patient`.

| Column | Django field type |
|---|---|
| `id` | `BigAutoField`, primary key |
| `name` | `CharField(150)`, required in forms |
| `phone` | `CharField(30)`, required in forms |
| `email` | `EmailField(254)`, optional in forms, stored as an empty string when omitted |
| `created_at` | `DateTimeField`, set on creation |
| `updated_at` | `DateTimeField`, set on every standard model save |

The database enforces the primary key and non-null columns. Django validates required values, lengths and the email format in the model form. Phone numbers are stored as text to preserve leading zeros and formatting. Contacts can be shared by multiple patients, so the table has no unique constraint on a contact field. The patient table has no outbound foreign keys. Appointments can reference each patient. The provider directory uses the existing user table.

The patient list uses a case-insensitive substring query over name and phone. At larger volumes, the unpaginated list and substring scans are the first places to measure. This slice adds no denormalized fields or search indexes.

## Appointments and availability

`scheduling.0002_appointment` creates `scheduling_appointment`.

| Column | Django field type |
|---|---|
| `id` | `BigAutoField`, primary key |
| `provider_id` | Required `ForeignKey` to `accounts_user` with `PROTECT` |
| `patient_id` | Nullable `ForeignKey` to `scheduling_patient` with `PROTECT` |
| `starts_at` | Timezone-aware `DateTimeField` |
| `duration_minutes` | `PositiveIntegerField` |
| `status` | `CharField(20)`, defaults to `AVAILABLE` |
| `is_archived` | `BooleanField`, defaults to false |
| `cancellation_reason` | Optional `TextField`, stored as an empty string when omitted |
| `created_at`, `updated_at` | `DateTimeField` set on creation and standard saves respectively |

One provider and one patient can each be referenced by many appointments. Django protects those referenced rows from deletion. Database checks require a positive duration, a known status, and an empty patient field for `AVAILABLE` or a patient for any booked status. The service checks that the scheduling account has the provider role and that active ranges are free. Start times are stored as UTC instants, and end times are derived from start plus elapsed minutes.

India Standard Time is applied at the clinic's input, reporting and display boundaries. Existing UTC timestamps and indexes continue to serve booking and overlap checks.

The `(provider_id, starts_at)` index narrows the candidate ranges for overlap checks. The `(status, starts_at)` index supports schedule queries by status and start. The overlap query filters candidates in SQL and checks their derived end times in Python. At higher volume, measure how many rows that second step scans for a busy provider.

## Appointment events

`scheduling.0003_appointmentevent` creates `scheduling_appointmentevent`.

| Column | Django field type |
|---|---|
| `id` | `BigAutoField`, primary key |
| `appointment_id` | Required `ForeignKey` to an appointment with `PROTECT` |
| `actor_id` | Required `ForeignKey` to the acting user with `PROTECT` |
| `event_type` | `CharField(40)` with status, provider reassignment and archive choices |
| `old_value`, `new_value` | Nullable `JSONField` for historical values |
| `created_at` | `DateTimeField`, set on creation |

Each appointment and each acting user can have many events. An index on `(appointment_id, created_at)` supports chronological timeline reads. Event data deliberately snapshots changes, including the status, a patient ID on booking, a cancellation reason, provider IDs on reassignment or the archive flag. Service code writes the matching payload and appointment update atomically. Foreign keys preserve the appointment and actor references, and application and admin routes expose no event editing or deletion.

## Care team and visit notes

`scheduling.0004_care_team_and_notes` adds the explicit `Appointment.supporting_providers` relationship and extends the event types with supporting-provider addition and removal and note creation and updates.

| Table | Columns and Django field types |
|---|---|
| `scheduling_supportingprovider` | `id` (`BigAutoField`), `appointment_id` and `provider_id` (required protected foreign keys), `assigned_at` (`DateTimeField`, set on creation) |
| `scheduling_visitnote` | `id` (`BigAutoField`), `appointment_id` and `author_id` (required protected foreign keys), `content` (required `TextField`), `created_at` and `updated_at` (`DateTimeField`, set on creation and standard saves respectively) |

`SupportingProvider` is the join table for the appointment-to-provider many-to-many relationship. The database enforces uniqueness on `(appointment_id, provider_id)`. The service verifies the provider role and prevents the scheduling provider from also holding the supporting assignment. Notes belong to one appointment and one author. They sort by `created_at` and then primary key. Assignment removal leaves note and audit rows intact. Notes have protected references to both the appointment and the author.

Assignment events retain the provider ID and assignment timestamp. Note events retain the note ID, author ID, and creation and update timestamps. Note updates store metadata from before and after the edit. The note body lives in the note table.

## Appointment list queries

The paginated list uses the existing appointment and supporting-provider indexes. Timestamp range filters compare the stored `starts_at` directly. The substring search on patient name and computed provider-name ordering are candidates for profiling at higher volumes. This slice adds no tables, columns or indexes.

Bulk availability also writes to the same `scheduling_appointment` table. The daily export reuses the appointment start-time and provider fields and adds no stored export data.

## Alert dismissals

`scheduling.0005_alert_dismissal` creates `scheduling_alertdismissal`.

| Column | Django field type |
|---|---|
| `id` | `BigAutoField`, primary key |
| `appointment_id` | Required protected foreign key to `scheduling_appointment` |
| `user_id` | Required protected foreign key to `accounts_user` |
| `dismissed_at` | `DateTimeField`, defaults to the current time |

One appointment and one user can each have many dismissal rows. A unique constraint permits one row per appointment and user. A second dismissal during the final hour updates the stored time. The database uses the existing appointment `(status, starts_at)` index and the unique dismissal pair for lookups. Alert counts are computed from current rows.

Dashboard counts and weekly rates are computed from scoped appointment rows. They add no tables or stored totals. If the data grows substantially, profile the conditional aggregate and weekly timestamp grouping before adding reporting indexes or materialized totals.

The calendar uses the appointment start field and computes the end from duration in the overlap query. It adds no tables or indexes. As the schedule grows, profile the query for a busy clinic-wide month because computed end times can still require scanning earlier candidates.

## Framework tables in local SQLite

These tables come from Django and were checked against the migrated SQLite schema. Types below are SQLite declarations. Columns are non-null unless marked nullable.

| Table | Columns and types |
|---|---|
| `accounts_user_groups` | `id` integer, `user_id` bigint, `group_id` integer |
| `accounts_user_user_permissions` | `id` integer, `user_id` bigint, `permission_id` integer |
| `auth_group` | `id` integer, `name` varchar(150) |
| `auth_group_permissions` | `id` integer, `group_id` integer, `permission_id` integer |
| `auth_permission` | `id` integer, `content_type_id` integer, `codename` varchar(100), `name` varchar(255) |
| `django_content_type` | `id` integer, `app_label` varchar(100), `model` varchar(100) |
| `django_admin_log` | `id` integer, `object_id` text nullable, `object_repr` varchar(200), `action_flag` smallint unsigned, `change_message` text, `content_type_id` integer nullable, `user_id` bigint, `action_time` datetime |
| `django_migrations` | `id` integer, `app` varchar(255), `name` varchar(255), `applied` datetime |
| `django_session` | `session_key` varchar(40), `session_data` text, `expire_date` datetime |

The three join tables represent many-to-many relationships and enforce uniqueness on each related pair. Content types have many permissions and admin log entries. Users also have many admin log entries. Django owns these tables and their constraints. The separate `scheduling_appointmentevent` table records clinic history.

## Deployment preparation

The same migrations define the PostgreSQL schema. Production settings select Psycopg via `DATABASE_URL`. SQLite keeps its immediate-write option. Provider time overlap remains a transactional application invariant shared by availability, booking and reassignment. The demo command uses the existing tables and services and adds no schema or stored reporting values.
