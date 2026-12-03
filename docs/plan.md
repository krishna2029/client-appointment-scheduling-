# Plan

## Estimate and actual time

The assignment suggested about **12 hours**, and I confirmed **12 hours of overall project work**, including planning, implementation, testing and deployment. The project records do not include a personal timesheet for each stage.

The estimates in the reconstructed draft were rough allocations. There were no confirmed per-stage estimates in the implementation log. The minute values below come from reported agent work sessions. They show how those slices were handled and cover only a portion of the overall project time.

## Session order

| Date | Slice | Recorded agent time | Reason for the order |
|---|---|---:|---|
| 29 Nov | Django foundation and email-based user model | ~7 min | Decide the user key before adding foreign keys or migrating. |
| 29 Nov | Authentication and roles | ~4 min | Set up protected views before they contain clinic data. |
| 30 Nov | Patients, providers and initial synthetic seed | ~5 min | Booking needs an existing patient and scheduling provider. |
| 1 Dec | Availability and shared capacity checks | ~7 min | Booking and recurrence depend on overlap protection. |
| 1 Dec | Booking, transitions, reassignment and audit writes | ~9 min | Put state changes and their history in the same transaction. |
| 1 Dec | Supporting providers and visit notes | ~6 min | Add care-team access once scheduling permissions are established. |
| 2 Dec | Appointment search and pagination | ~5 min | Give staff a usable schedule table before adding another view. |
| 2 Dec | Recurring availability and daily CSV | ~6 min | Reuse existing capacity checks and date filters. |
| 2 Dec | Read-only timeline | ~3 min | Display events already produced by the write services. |
| 2 Dec | Unconfirmed alerts | ~5 min | Alert eligibility depends on the existing booking states. |
| 2 Dec | Dashboard | ~5 min | Add scoped counts and weekly outcomes after the data rules settle. |
| 2 Dec | Calendar | ~6 min | Reuse the scoped schedule queries for a read-only view. |
| 2 Dec | Release handover | ~4 min | Record what was verified and what still needed a live check. |
| 2 Dec | Production preparation | ~9 min | Prepare hosting, rehearse migrations and test PostgreSQL races. |
| 3 Dec | Interface refinement | ~14 min from first to last code edit | Improve readability after the hosted workflows were working. |
| 3 Dec | Demo identity update | ~3 min | Update synthetic records in place and check that reruns preserve history. |
| 3 Dec | Hosted patient updates and IST | ~6 min | Verify the example data and clinic-local schedule. |

The first twelve implementation slices account for about 68 recorded minutes. Manual hosting, review and the hosted acceptance walkthrough did not have separately recorded durations.

## Scope and time trade-offs

The table and scheduling rules came before charts and styling. I kept the ten required goals and left out the stretch features, including reminders and patient self-service. Recurring availability has a cap of 93 days and 500 candidate slots, and the calendar feed is capped at 45 days. The bounds kept the first release practical without a task queue or a separate service.

## Release handover

The first Render attempt exposed a signing key that failed Django's production check. The next failed during database startup because the pooler URI was malformed. Generating the key with Django and encoding the database password in the complete session-pooler URI resolved those issues. The setup and recovery commands are in the [deployment guide](deployment.md).

### End-to-end acceptance checklist

| Goal | What to check with synthetic records |
|---|---|
| Accounts and roles | Sign in as front desk and provider. Check that direct requests obey role and record permissions. |
| Slots | Create and edit a slot, reject an overlap, book the same row, then archive and restore it. |
| Visit notes | Add notes as two providers. Check the order and author-only editing. |
| Status | Complete the normal visit lifecycle. Verify cancellation reasons, invalid transitions and the no-show start rule. |
| Care team | Add and remove a supporter. Check list and detail access and denied status changes as a supporter. |
| Appointment list | Combine patient search, dates, provider and status filters. Check results, sort order and the next page. |
| Bulk and CSV | Create recurring slots, skip an actual booking collision and download a filtered daily CSV. |
| Dashboard | Check the four KPIs and chart rendering under both role scopes. |
| Timeline | Check the actor, time, transitions, cancellation reason, assignment changes and note events. |
| Alerts | Check the 24-hour list and badge, dismissal and final-hour reappearance. |

### 3 December 2026 — Public acceptance

Chrome exercised all ten goals on the hosted app with synthetic records. It verified both dashboards, calendar filtering and event links, the daily CSV, and a dismissed alert reappearing in its final hour. Test appointments and slots created for the walkthrough were later archived through the application. The final reconciliation rechecked the public repo, all four reviewer sign-ins, the seeded schedule and the live IST calendar.

### Final automated checks

| Check | Result on the final code at `c74c30e` |
|---|---|
| Django system and migration checks | Passed, with no new or unapplied migrations locally. |
| SQLite suite | 122 passed and 2 PostgreSQL-only race tests skipped. |
| Disposable PostgreSQL 18.2 suite | All 124 passed, including both PostgreSQL race tests. |

The database suites ran locally. The live sign-in and browser checks are separate evidence. [SUBMISSION.md](../SUBMISSION.md) contains the reviewer handoff.
