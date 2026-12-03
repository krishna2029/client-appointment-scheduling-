# Schema

The checked-in migrations produce seven application tables and nine Django framework tables. The tables below were checked against Django's migration state and fresh SQLite and PostgreSQL 18.2 databases. Only schema metadata was read.

The column types in the tables are Django types. PostgreSQL uses `bigint` for `BigAutoField`, `integer` for `AutoField`, and the referenced key's type for each foreign key. Numeric primary keys are identity columns on PostgreSQL and integer primary keys on SQLite. PostgreSQL uses `timestamp with time zone` for `DateTimeField` and `jsonb` for event payloads. SQLite declares datetimes as `datetime` and stores event JSON as text with validation checks. Columns are non-null unless marked nullable. Defaults described below are ORM behavior.

## Application tables

All seven application tables have a `BigAutoField` primary key named `id`. The numbered migrations are `accounts.0001_initial` and `scheduling.0001_initial` through `0005_alert_dismissal`.

| Table | Columns besides `id` |
|---|---|
| `accounts_user` | `email` EmailField(254), unique. `password` CharField(128), encoded hash or unusable-password marker. `role` CharField(10). `first_name`, `last_name` CharField(150), blank allowed. `is_active` BooleanField, default true. `is_staff`, `is_superuser` BooleanField, default false. `date_joined` DateTimeField, default now. `last_login` DateTimeField, nullable. |
| `scheduling_patient` | `name` CharField(150). `phone` CharField(30). `email` EmailField(254), blank allowed and stored as an empty string when omitted. `created_at`, `updated_at` DateTimeField, managed on creation and normal saves respectively. Patient email and phone may be shared. |
| `scheduling_appointment` | `provider_id` FK to `accounts_user`. `patient_id` nullable FK to `scheduling_patient`. `starts_at` DateTimeField. `duration_minutes` PositiveIntegerField. `status` CharField(20), default `AVAILABLE`. `is_archived` BooleanField, default false. `cancellation_reason` TextField, blank allowed. `created_at`, `updated_at` DateTimeField, managed on creation and normal saves. |
| `scheduling_supportingprovider` | `appointment_id` FK to `scheduling_appointment`. `provider_id` FK to `accounts_user`. `assigned_at` DateTimeField, set on creation. |
| `scheduling_visitnote` | `appointment_id` FK to `scheduling_appointment`. `author_id` FK to `accounts_user`. `content` TextField. `created_at`, `updated_at` DateTimeField, managed on creation and normal saves. Notes default to order by creation time and primary key. |
| `scheduling_appointmentevent` | `appointment_id` FK to `scheduling_appointment`. `actor_id` FK to `accounts_user`. `event_type` CharField(40). `old_value`, `new_value` JSONField, both nullable. `created_at` DateTimeField, set on creation. |
| `scheduling_alertdismissal` | `appointment_id` FK to `scheduling_appointment`. `user_id` FK to `accounts_user`. `dismissed_at` DateTimeField, default now. |

## Relationships

A scheduling provider or patient can each have many appointments. Every slot has a provider, and an available slot has no patient. Providers and appointments also have a many-to-many relationship through `scheduling_supportingprovider`. Each note, event or dismissal belongs to one appointment and one user. The corresponding user roles are checked in the application.

All scheduling foreign keys use Django's `PROTECT` deletion policy. The database foreign keys enforce references. They were created as deferrable, initially deferred constraints on both inspected databases. Their SQL delete action is `NO ACTION`. The Django `PROTECT` behavior is applied by the ORM.

## Constraints and indexes

Every table has a primary key. The following table lists the application constraints and indexes beyond those primary keys. Django creates indexes to back unique constraints.

| Table | Checks and unique constraints | Additional indexes |
|---|---|---|
| `accounts_user` | Unique `email`. `accounts_user_valid_role` permits `FRONT_DESK`, `PROVIDER`, or an empty role for a superuser. | PostgreSQL also has an email pattern index. |
| `scheduling_patient` | No additional checks or unique fields. | None. |
| `scheduling_appointment` | `appt_duration_positive` requires `duration_minutes > 0`. The underlying positive integer also checks `>= 0`. `appt_status_matches_patient` requires no patient for `AVAILABLE`, or a patient for one of the six booked statuses. | `appt_provider_start_idx` on `(provider_id, starts_at)`, `appt_status_start_idx` on `(status, starts_at)`, and the `patient_id` FK index. The provider FK has no separate index. |
| `scheduling_supportingprovider` | `unique_appointment_supporter` on `(appointment_id, provider_id)`. | Individual FK indexes on `appointment_id` and `provider_id`. |
| `scheduling_visitnote` | No additional check or unique constraint. | Individual FK indexes on `appointment_id` and `author_id`. |
| `scheduling_appointmentevent` | SQLite checks that non-null `old_value` and `new_value` are valid JSON. PostgreSQL uses `jsonb`. The event choices are Django choices. | `appt_event_appt_time_idx` on `(appointment_id, created_at)` plus the individual appointment and actor FK indexes. |
| `scheduling_alertdismissal` | `unique_appointment_alert_dismissal` on `(appointment_id, user_id)`. | Individual FK indexes on `appointment_id` and `user_id`. |

The booked statuses are `REQUESTED`, `CONFIRMED`, `CHECKED_IN`, `COMPLETED`, `NO_SHOW` and `CANCELLED`. Archive is a separate Boolean. The service enforces the transition rules, cancellation reasons, no-show timing, authorization and note ownership. It also prevents the scheduler from being their own supporter.

The overlap rule is an application invariant. Inside a transaction, the service locks capacity and checks that no reserved interval starts before the new end and ends after the new start. This allows adjacent slots. Unarchived availability and active bookings reserve time. An active booking still reserves it after archiving. The rule depends on status, archive state and a derived end time, so it lives in one shared service.

## Django framework tables

This inventory describes the migrated tables. `auth_group_permissions` uses a `BigAutoField` in the migrated schema, while the runtime auth app's automatically generated relation reports an `AutoField`. The database type below follows migrations. Foreign key delete policies shown are Django ORM policies.

| Table | Columns and types | Keys, checks and indexes |
|---|---|---|
| `accounts_user_groups` | `id` BigAutoField, `user_id` FK to `accounts_user`, `group_id` FK to `auth_group`. Both FKs use `CASCADE`. | PK `id`, unique `(user_id, group_id)`, individual FK indexes. |
| `accounts_user_user_permissions` | `id` BigAutoField, `user_id` FK to `accounts_user`, `permission_id` FK to `auth_permission`. Both FKs use `CASCADE`. | PK `id`, unique `(user_id, permission_id)`, individual FK indexes. |
| `auth_group` | `id` AutoField, `name` CharField(150). | PK `id`, unique `name`, plus a PostgreSQL name pattern index. |
| `auth_group_permissions` | `id` BigAutoField, `group_id` FK to `auth_group`, `permission_id` FK to `auth_permission`. Both FKs use `CASCADE`. | PK `id`, unique `(group_id, permission_id)`, individual FK indexes. |
| `auth_permission` | `id` AutoField, `name` CharField(255), `content_type_id` FK to `django_content_type` with `CASCADE`, `codename` CharField(100). | PK `id`, unique `(content_type_id, codename)`, content type FK index. |
| `django_content_type` | `id` AutoField, `app_label` CharField(100), `model` CharField(100). | PK `id`, unique `(app_label, model)`. |
| `django_admin_log` | `id` AutoField, `action_time` DateTimeField default now, `user_id` FK to `accounts_user` with `CASCADE`, nullable `content_type_id` FK to `django_content_type` with `SET_NULL`, nullable `object_id` TextField, `object_repr` CharField(200), `action_flag` PositiveSmallIntegerField, `change_message` TextField. | PK `id`, check `action_flag >= 0`, individual user and content type FK indexes. `object_id` is text, with no direct row reference. |
| `django_migrations` | `id` BigAutoField, `app` CharField(255), `name` CharField(255), `applied` DateTimeField default now. | PK `id`. |
| `django_session` | `session_key` CharField(40), `session_data` TextField, `expire_date` DateTimeField. | PK `session_key`, `expire_date` index, plus a PostgreSQL session-key pattern index. |

The three junction tables implement user-to-group, user-to-permission and group-to-permission many-to-many relations. Content types have one-to-many links to permissions and admin logs, and users have one-to-many links to admin logs. Django owns those tables. Clinical history uses `scheduling_appointmentevent`.

## Deliberate duplication and derived values

The appointment stores current status for schedule queries. The audit table also keeps old and new values, including status, provider IDs and cancellation reasons when relevant. That preserves history without replaying events to find a current status. Note events keep metadata, while the note row stores the current text.

End time is derived from start plus duration. Alert eligibility and dashboard totals are calculated on demand. IST is used for input, display and reporting boundaries, while stored appointment times represent UTC instants.

## At 100x the data

I would measure the provider overlap scan first. Its index narrows candidates by provider and start, but older candidates can still require end-time comparisons in Python. Patient-name search and match counts on the appointment list, the unpaginated patient directory and weekly dashboard aggregation are the next areas to profile. Calendar range limits and table pagination already reduce response sizes. There is no measured 100x load result.
