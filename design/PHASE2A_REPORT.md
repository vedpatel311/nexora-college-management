# Phase 2A — admissions, enrollment and email

## Workflow and reused foundation

The existing four-field Admissions form now submits to the same FastAPI API and stores one application per normalized email/admission cycle. Exact retries return its original reference; changed applications in the same cycle receive a conflict instead of overwriting data. A new cycle allows a genuine repeat. Acknowledgment, admin notification and a portal notification are committed with the application. No account exists until approval.

Admin → Admissions provides MySQL counts, name/email/reference/Student ID search, course/status/cycle/date filters, pagination, details, confirmation, decisions, history and email states. Approval atomically creates one permanent Student ID, inactive pending account, student profile, programme/cycle enrollment and activation email. Repeated/concurrent approval returns the same result. Existing-account email conflicts roll back without changing that account. Rejection preserves the application and records private reasons separately from the optional applicant-facing message.

Activation creates the student's Argon2id password and activates the existing cookie/session authentication. Email and Student ID resolve to the same account. Hashed, expiring, single-use tokens support activation and password reset; successful changes invalidate other links and sessions. Activation resend is admin-only, with a five-minute cooldown and an hourly admin limit. Public forms/authentication have database-backed limits and origin checks; authenticated writes retain CSRF protection.

The existing `Admission`, `User`, `Student`, `Enquiry`, `Programme`, `PublicCourse`, sessions, role dependencies, course editor, public layouts and ERP table/form styles were extended. No new frontend framework or parallel account system was introduced. Existing student academic APIs remain ownership-protected. Academic modules were not expanded in this stage. Website tuition never creates dues or paid records.

Contact inquiries now have references, idempotent retries, acknowledgment/admin emails, portal notifications, search/date/status filters, internal notes and append-only Open → In Progress → Resolved history. They never create student accounts.

## Files

- Backend added: `app/security.py`, `admission_service.py`, `auth_api.py`, `account_service.py`, `mail_service.py`, `email_worker.py`, `inquiry_service.py`, `notification_api.py`.
- Backend extended: `app/main.py`, `models.py`, `database.py`, `admissions.py`, `public.py`.
- Database: frozen `migrations/versions/0001_foundation.py`, new `0014_admission_lifecycle.py`, `0015_regular_programme_links.py`, optional `mysql_history_guards.sql`.
- UI added: `frontend/account.html`, `frontend/js/account.js`, `frontend/js/admin-admissions.js`. UI extended: `frontend/admissions.html`, `frontend/login.html`, `frontend/staff.html`, `frontend/js/admissions.js`, `frontend/js/login.js`, `frontend/js/contact.js`, `frontend/js/staff.js`, `frontend/css/public.css`, `frontend/css/erp.css`; all reuse the approved shell.
- Tests/tools: `tests/test_phase2a.py`, updated `test_workflows.py`, `test_admissions_selection.mjs`, new `scripts/verify_phase2a.py`, `pytest.ini` for direct pytest import resolution.
- Configuration/documentation: `.env.example`, `README.md`, `IMPLEMENTATION_CHECKLIST.md`, this report and `design/verification/phase2a-live-report.json`.

## Applied migrations and preservation

MySQL is at **0015**. Migration 0014 adds cycles, database sequences, enrollment, histories, account tokens, encrypted outbox, portal notifications and rate buckets; existing users remain active, old admission/enquiry history is imported, and existing enrolled relationships are retained. Email-only uniqueness becomes email+cycle uniqueness. Legacy `enrolled` becomes `approved`, with its former value retained in history. No records were deleted or reset.

Migration 0015 adds missing regular programme links only: BCA/B.Sc. IT six semesters and MCA/M.Sc. IT four, explicitly approved by the user. Existing programme links are retained. Honours is not automatically selected at enrollment.

The first 0014 run reached optional MySQL history triggers but MySQL rejected trigger creation under binary logging without elevated privileges (error 1419). The migration was made resumable, the optional trigger step removed, and it resumed successfully without duplicating backfills or changing MySQL privileges/settings. ORM and application SQL guards enforce append-only history. `mysql_history_guards.sql` is available for an authorized DBA to add independent server enforcement; it was **not** installed. The baseline migration is now frozen so later model changes do not break fresh upgrades.

## API changes

Existing `/api/auth/me`, `/logout`, `/dashboard/{role}`, `/programmes` and legacy admission/list/enroll contracts remain. Review now automatically enrolls; the old enroll route is restricted to previously approved, unenrolled legacy records and no longer accepts a chosen password or ID.

| Endpoint | Behavior |
| --- | --- |
| `POST /api/admissions` | Four-field application; optional Idempotency-Key |
| `GET /api/admissions/options` | Open cycle and MySQL-backed available courses |
| `GET /api/admin/admissions/search`, `/{id}` | Filters/pages, details/history/mail states |
| `POST /api/admin/admissions/{id}/review` | Atomic approval/enrollment or rejection |
| `POST /api/admin/admissions/{id}/resend-activation` | Limited secure resend |
| `GET/POST /api/admin/admission-cycles`, `/{id}/activate` | Cycle administration |
| `POST /api/auth/login` | Existing email login plus Student ID |
| `POST /api/auth/activate`, `/forgot-password`, `/reset-password` | Account lifecycle |
| `POST /api/enquiries` | Inquiry with queued notifications |
| `GET /api/admin/enquiries/search`, `/{id}` | Inquiry filters/details/history |
| `POST /api/admin/enquiries/{id}/status` | Status and internal notes |
| `GET /api/admin/email-outbox`, `/email-configuration` | Sanitized state/configuration |
| `POST /api/admin/email-outbox/{id}/retry` | Retry failed job only |
| `GET /api/admin/notifications`, `POST /{id}/read` | In-portal notifications |

All `/api/admin/*` above require the existing admin role. Public account pages are `/activate`, `/forgot-password`, `/reset-password`. Token links use URL fragments and are immediately removed from browser history; tokens do not appear in HTTP request URLs. Validation errors omit submitted values.

## Email templates and delivery

Eight branded, responsive HTML/plain-text templates: application received, new application admin alert, admission approved/activation, rejection update, activation resend, password reset, inquiry acknowledgment, new inquiry admin alert. Passwords are never emailed. Account token tables store hashes only; the necessary email link is encrypted in the outbox, then written to private local capture files or sent through configured SMTP. Admin APIs expose states, not bodies or links.

Jobs have unique event keys, QUEUED/SENDING/SENT/FAILED states, attempt counts, leases, fencing, bounded retries/backoff and sanitized errors. Workers claim with MySQL row locking/SKIP LOCKED and send outside DB transactions. Five-minute stale leases recover after a restart. A stable Message-ID helps identify duplicates. SMTP cannot guarantee exactly-once delivery across a crash after acceptance but before the database commit; inbox delivery is not proven by SMTP acceptance.

The chosen mode is saved on each queued job. Capture backlog stays capture even after enabling SMTP. Explicit retry of a failed job adopts the current mode; already SENT captures are never automatically resent. Capture SENT means a private `.eml` exists, not a transmitted email. Preserve `.local/mail.key` securely with database backups; losing it prevents reading pending payloads. `.local/`, `.env` and `.demo-password` remain ignored. Capture files contain private single-use links and should not be shared or committed.

## Local configuration and worker

Current user choice: **capture mode, sending disabled**. The private `.env` was not printed or overwritten. Start the server and worker in separate zsh terminals from the project root:

```zsh
source .venv/bin/activate
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8002 --no-access-log
```

```zsh
source .venv/bin/activate
python -m app.email_worker --poll 5
# Or process currently due jobs once:
python -m app.email_worker --once
```

Without SMTP, the defaults are `EMAIL_MODE=capture`, `EMAIL_ENABLED=false`; captures are private `.local/mail-capture/outbox-ID.eml`. Account links default to `http://127.0.0.1:8002`; set `PUBLIC_BASE_URL` to match your running port. Activation expiry defaults to `ACTIVATION_HOURS=24`, reset to `RESET_MINUTES=30`.

To enable Gmail later, privately configure the variables listed in `.env.example`: SMTP_HOST=smtp.gmail.com, SMTP_PORT=587, SMTP_USE_STARTTLS=true, SMTP_USERNAME, SMTP_PASSWORD, MAIL_FROM_NAME, MAIL_FROM_EMAIL and ADMISSIONS_ADMIN_EMAIL. Use an App Password, not a normal Google password. Google requires 2-Step Verification and some accounts restrict App Password availability ([official Google instructions](https://support.google.com/accounts/answer/185833)). Never paste these values in chat. Then explicitly set EMAIL_MODE=smtp and EMAIL_ENABLED=true; restart server and worker. For public hosting use HTTPS PUBLIC_BASE_URL and SESSION_SECURE=true.

```zsh
# Only after privately configuring and explicitly enabling SMTP:
python -m app.email_worker --check-smtp
```

This checks STARTTLS/authentication without sending. It was not run against Gmail because credentials are absent and the user chose capture. Missing/disabled SMTP causes a sanitized failed job, not loss of the saved application. Admin → Email Outbox shows failures and permits retry after configuration is corrected.

## Verification

See the safe live report at `design/verification/phase2a-live-report.json`. Actual MySQL HTTP checks passed for four programmes: concurrent double submissions yield one reference/application, eight concurrent approval requests yield four permanent IDs and exactly four accounts/enrollments, and no fee obligations are added. Two concurrent capture workers processed messages; restarting found no duplicate jobs. All four accounts activated, rejected reused links, logged in by ID/email, loaded their own Student Dashboard, rejected admin/faculty access and logged out. Inquiry submission/history/statuses and all public/course routes passed. Synthetic records are explicitly labeled and retained; the first check's synthetic applications were also retained after the timestamp-precision check was corrected.

Results: **73 passed**, one existing Starlette/httpx deprecation warning. Both JS form-behavior tests, all frontend JS syntax checks and dependency integrity pass. Actual MySQL also passed captured password reset/single-use/login, rejection without an account/enrollment, private-note exclusion and existing faculty/student login/dashboard/logout/forbidden-admin checks.

Automated commands:

```zsh
python -m pytest -q
node tests/test_admissions_selection.mjs
node tests/test_contact_form.mjs
python -m pip check
# Opt-in: adds labeled synthetic records to the configured local database:
python -m scripts.verify_phase2a
```

The Python suite includes invalid/missing inputs, closed courses/cycles, retries/repeat-cycle policy, atomic rollback, immutable history, conflicts/rejection, all four approvals, token expiry/reuse/resend, matching/strong passwords, reset/session revocation, ID/email login, role isolation, CSRF/origin/limits, capture/template privacy, queued-mode retention, mocked Gmail STARTTLS/auth/send, transient failure/backoff, stale-worker recovery and safe admin retry. Existing academic permission/migration tests remain included. See the README's latest result count. Public JS behavior tests and all JS syntax checks pass; dependency integrity passes.

## Manual end-to-end review and limits

1. Open `/courses`, choose a programme's Apply Now; verify `/admissions?course=...` selects it. Submit the four fields and retain the reference.
2. Sign in as your existing admin at `/login`. Open Admissions, filter/search the reference, open Details and inspect the two queued messages and initial history. Approve & Enroll and confirm; inspect the Student ID and PENDING_ACTIVATION state.
3. Keep the worker running. In Email Outbox check the mode and captured state. Open the private activation `.eml` locally, follow its link, choose a matching strong password and sign in by ID and by email. Check logout and role denial. Reopening the used link must fail.
4. Use Forgot Password and the newly captured reset link. Expiry/reuse and old-session invalidation are covered in automated tests. For an expired unused activation, wait for expiry or configure a short expiry in an isolated test environment; admin resend is available after its cooldown.
5. Submit a separate labeled application, reject with an internal note and an optional separate applicant message. Inspect history and the captured rejection email; no account should appear for it.
6. Submit Contact, then Admin → Contact Enquiries; search, move to In Progress, add notes, resolve and inspect history/notifications. Review Email Outbox failures/retries in an isolated test environment.

Live Gmail connectivity/inbox delivery remain unverified; STARTTLS/auth/transport were tested with mocks. Browser screenshots, responsive rendering, accessibility and interactive dialog review remain unverified because no connected browser is available and native capture is blocked by macOS permissions. No visual-completion claim is made. App-enforced history immutability is tested; independent DB trigger enforcement needs DBA installation. Admission cycles do not yet change the existing academic modules' cohort scoping. Server-side student details are already ownership-protected; full academic-year scheduling and unrelated modules remain outside this admission stage.
