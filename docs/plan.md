# Plan

## Estimate and actual time

I set an original budget of **12 hours** and confirmed **12 hours of overall project effort**. That includes planning, studying, reviewing AI-assisted changes, deployment and manual testing. The project records have no complete personal timesheet by task. The original estimates below add up to 720 minutes, including the debugging buffer. The reported minutes come from individual AI-assisted implementation sessions in the project log. They cover part of the work and cannot reconstruct my full time breakdown.

| Task | Original estimate | Reported implementation time | Why it came here |
|---|---:|---|---|
| Requirements and planning | 30 min | Not recorded | Fix the ten required goals, clinic roles and scheduling rules before writing code. |
| Django foundation | 30 min | 7 min | Configure email login before migrations create foreign keys to the user model. |
| Authentication and permissions | 30 min | 4 min | Protect clinic routes before exposing any clinic data. |
| Patient and provider management | 30 min | 5 min | Give the booking workflow patients and providers to select. |
| Availability slots | 45 min | 7 min | Establish overlap and archive rules before booking slots. |
| Appointment lifecycle | 75 min | 9 min | Keep booking, status changes, reassignment and audit writes consistent. |
| Supporting providers and notes | 30 min | 6 min | Extend access after ownership and status permissions are in place. |
| Search and pagination | 30 min | 5 min | Make the role-scoped schedule usable before adding a calendar. |
| Bulk availability and CSV | 30 min | 6 min | Reuse the existing capacity checks and date filters. |
| Audit timeline | 30 min | 3 min | Display the events the write services already record. |
| Unconfirmed alerts | 30 min | 5 min | Use the Requested state and scheduled starts to calculate eligibility. |
| Dashboard analytics | 45 min | 5 min | Build scoped counts and weekly rates after the booking outcomes are defined. |
| Calendar integration | 30 min | 6 min | Add a read-only view over the scoped schedule. |
| End-to-end testing | 75 min | Partially recorded | Check each slice, then exercise the workflows on the hosted service. |
| Deployment | 45 min | 9 min production preparation plus manual hosting | Verify the PostgreSQL path and production settings before hosting. |
| Documentation and submission | 75 min | Not fully recorded | Update the starter docs as features land and assemble the reviewer handoff. |
| Debugging buffer | 60 min | Not separately recorded | Handle issues found during implementation and deployment. |

## Session order and changes in priorities

- **29–30 November:** Set up Django, sign-in and the role rules, then added patients, providers and initial synthetic data.
- **1 December:** Built availability and overlap checks first. Booking, reassignment and care-team access could then reuse the same records and permissions.
- **2 December:** Added the schedule table, recurring slots, CSV, timeline and alerts before charts and the calendar. Tests caught problems at each layer while the workflows were still small. Prepared the release once the feature suite passed.
- **2–3 December:** Hosting took priority over polishing the interface. Fixed two Render setup failures and exercised the ten required goals on the hosted demo. Refined the interface after that walkthrough, then updated the synthetic identities and clinic time display to IST. The logs record about four minutes for release handover, 14 minutes from first to last edit for the interface refinement, three minutes for the local demo identity update and six minutes for hosted patient updates and IST. These are partial timings. The full hosted acceptance and manual hosting durations are unavailable.

## Scope and time trade-offs

I kept the ten required goals and left the stretch work out, including reminders and patient self-service. The calendar stayed read-only, so moving an appointment always goes through the existing forms and server rules. Recurrence is limited to 93 days and 500 candidate slots, and calendar requests to 45 days. Those bounds keep these operations manageable on the free web service without a background worker.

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

### Final submission recheck

The intended release was GitHub `main` at `0e0c81b`. The clinic application and migrations were unchanged from `7f548c3` through that revision. Render served the same theme, calendar and chart assets byte for byte and used IST. The public responses did not identify the running Git SHA. I could verify behavior and files from the public URL, while the exact SHA requires the deployed event in the Render dashboard.

- The public HTTPS login returned HTTP 200 with HSTS. All four reviewer accounts signed in and out. Direct access to the other role's dashboard returned 403. The provider account was also denied patient management, alerts, CSV and bulk generation.
- Both roles' dashboard charts and IST calendar rendered at 1280 px and 390 px in Chrome. The mobile navigation opened and closed. The loaded calendar feed returned IST offsets and limited the new bookings to the correct role scope. These were browser viewport checks.
- The initial alert list and badge showed zero. Codex booked two new requests through the normal forms using existing synthetic patients. At the time of the check, the 17:10 IST request showed **Final hour**, the 20:25 IST request showed **Within 24 hours**, and the badge showed two. The provider could open their own booking and received 404 for the other provider's booking. These examples naturally age out. The earlier acceptance covers dismissal and timed reappearance, and the isolated suite covers the exact boundary.

### Final automated checks

| Check | Result on `0e0c81b` |
|---|---|
| `manage.py check` | Passed. |
| `manage.py makemigrations --check --dry-run` and `manage.py migrate --check` | No model changes and no unapplied migrations after applying them to fresh databases. |
| `manage.py test --verbosity 1 --noinput` on in-memory SQLite | 122 passed and 2 PostgreSQL-only race tests skipped (59.898 seconds). |
| Same suite on disposable PostgreSQL 18.2 | All 124 passed, including the two PostgreSQL race tests (69.321 seconds). |
| `manage.py check --deploy --fail-level WARNING` with local Render-style settings | Passed. Settings silence the HSTS subdomain and preload suggestions because HSTS applies to the host only. |
| `collectstatic --noinput` with production storage | 130 files copied and 390 post-processed. Verified manifest paths for the theme, chart and calendar scripts, and Django admin CSS. |

The automated checks used isolated local databases. Production verification used the normal application pages and synthetic demo accounts. [SUBMISSION.md](../SUBMISSION.md) gives the reviewer handoff.

### Git history review

The public `main` had 21 commits at verification. The assignment files started in `ec7748e`. Separate commits cover the account foundation, authentication, patient records, availability, bookings, care teams, list, recurrence and CSV, timeline, alerts, dashboard and calendar. Feature commits also update the starter docs. Later commits show release setup (`ad73f10`), corrections to the deployment guide (`3424d8d`), the UTC-to-IST change (`7f548c3`) and the corrected reviewer logins (`c74c30e`). The history review found no production credential in the checks of tracked files and reachable Git objects. The reviewer password is public by design and belongs only to synthetic demo accounts.
