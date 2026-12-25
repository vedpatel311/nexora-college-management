# Student management — implementation and safe release notes

Working-tree implementation prepared on 11 November 2026. **Not committed, pushed,
migrated onto local/hosted MySQL, or deployed.** Publication requires the user's
explicit instruction **“Commit and deploy Nexora.”**

## Discovery and staged implementation

The inspected baseline passed 168 Python tests. Existing code provides cookie
sessions, CSRF/role enforcement, a unique student-to-user link, unique enrollment
numbers, configured programme semester counts, faculty subject assignments,
atomic admission approval/enrollment, account activation, encrypted durable email
jobs, read-only student academic pages and a limited Admin student listing.
The new module reuses these identities, relationships and transactions.

Stages B–D add profile/enrollment metadata, immutable audit events, version checks,
Admin APIs, owned Student contact editing and a restricted Faculty directory.
Stage E adds the corresponding views to the existing ERP shell. Stages F–G verify
admissions/activation/email compatibility, browser behavior and populated MySQL
migration safety. The baseline's generic Admin academic endpoints remain available
for existing callers; the new directory uses server-side pagination.

## Data and identifiers

Migration **0016_student_management**, after 0015, extends `students` rather than
adding a parallel profile table. It adds optional structured names, DOB, gender,
contact/address/emergency fields, admission date, academic year, batch, section,
roll number, expected graduation year, enrollment/document states, actor/time
metadata and a version. The registered email stays in `users`; the admission
link stays in `admissions`/`enrollments`.

Existing full names, emails, enrollment numbers, passwords, sessions, account
states, admission timestamps and academic records are not replaced. Structured
names are left blank until explicitly supplied; they are not guessed by splitting
existing full names. Legacy record-creation dates remain unknown rather than
being assigned a false historical timestamp. New approvals copy only known facts:
the validated admission phone, cycle code as batch and actual enrollment date.
Academic year and graduation year remain configurable, not inferred from a course.

Enrollment numbers retain the established `NEX{cycle-year}{sequence:04d}` format.
`number_sequences` uses transactional MySQL LAST_INSERT_ID increments. Existing
numbers are checked and skipped, and the database unique constraint is the final
collision barrier. No update endpoint accepts an enrollment number or user ID.
The same enrollment number remains the Student ID used for login.

Roll numbers are unique within programme, semester, academic year, batch and
section. A nullable unique `roll_scope_key` stores SHA-256 of that normalized
scope, avoiding MySQL's NULL-in-composite-key loophole. Batch and academic year
are required when assigning a roll. Academic year uses consecutive `YYYY-YYYY`.
Semester bounds come from the actual `programmes.semesters` configuration.

`student_history` stores affected student, authorized actor, action, UTC timestamp,
changed field names and a bounded reason. Old/new private identity/contact values
are not duplicated in audit history. CSV exports produce a count/field audit entry
without duplicating all exported student data. ORM and application SQL guards
reject updates/deletes to history. These app-level guards do not replace database
administrator access controls; no privileged global triggers are installed.

## Enrollment and account state

Enrollment and account activation are distinct. Approval creates an active
*enrollment* with a pending-activation *account*, as before. The new lifecycle does
not change passwords, revoke history or delete/deactivate accounts.

| Current enrollment | Permitted next states |
| --- | --- |
| pending | active, on_hold, withdrawn |
| active | on_hold, graduated, withdrawn |
| on_hold | active, withdrawn |
| graduated / withdrawn | terminal; separate reviewed re-enrollment required |

Status changes require a current version, reason and explicit confirmation.
All edits lock the student and check the loaded version; ORM version predicates
also reject concurrent overwrites. Document states are pending, needs_review and
verified, with verifier/time metadata. This is administrative verification status;
no private document upload/storage is introduced.

Profile completeness measures five contact fields: phone, address, city, state
and postal code. Optional DOB, gender, middle name and emergency details do not
reduce the score. Registered email is read-only: changing it requires a separate
verified account-email correction flow. Faculty section/cohort assignments do
not yet exist; access uses the existing assigned subject's programme + semester.
No assignment means no directory access. Faculty receives no email, phone,
address, DOB, emergency, document or account-activation data.

## API and UI

| Role | Endpoint | Behavior |
| --- | --- | --- |
| Admin | GET /api/admin/students | Paginated search, course/semester/batch/year/status filters, allowlisted sorting |
| Admin | GET /api/admin/students/options | Configured programmes, batches, allowed status transitions |
| Admin | GET /api/admin/students/statistics | Real database counts by programme, semester, state, document status |
| Admin | GET /api/admin/students/export | Filtered CSV; up to 1000 rows; 5 exports/hour; spreadsheet formula escaping |
| Admin | GET /api/admin/students/{id} | Explicit profile DTO and linked admission summary |
| Admin | POST /api/admin/students/{id}/profile | Permitted personal/contact corrections |
| Admin | POST /api/admin/students/{id}/enrollment | Academic corrections with configured semester validation |
| Admin | POST /api/admin/students/{id}/status | Confirmed lifecycle transitions |
| Admin | POST /api/admin/students/{id}/documents | Document verification state/actor/time |
| Admin | GET /api/admin/students/{id}/history | Paginated immutable student audit |
| Admin | GET /api/admin/students/{id}/admission-history | Existing admission decision history |
| Admin | POST /api/admin/students/{id}/reconcile | Fill only missing facts from a linked approved admission |
| Admin | GET /api/admin/student-reconciliation | Paginated unlinked approved legacy admissions and eligibility |
| Admin | POST /api/admin/admissions/{id}/reconcile-student | Explicit link to an existing registered student account/profile |
| Student | GET /api/student/profile | Extended owned profile; original name/email/enrollment/programme/semester keys retained |
| Student | POST /api/student/profile/contact | Only contact/address/emergency fields; 30 attempts/hour |
| Faculty | GET /api/faculty/students | Paginated, assignment-scoped academic directory |
| Faculty | GET /api/faculty/students/{id} | Academic DTO only; unassigned records return 404 |

Protected writes use the existing session and X-CSRF-Token. Request schemas reject
extra/protected fields. Versions and reasons are server checked. Search terms are
bound parameters, `%`/`_` are escaped as literals, and sort columns are allowlisted.
Exports require Admin authorization and exclude DOB/address/emergency data.

Admin → Students provides filters, compact statistics, CSV, profile/edit dialogs,
document/status controls, audit pagination, admission history and explicit legacy
review. Student → Profile provides academic/contact details and contact editing.
Faculty → Student Directory provides only authorized academic data. The existing
four-panel Student Dashboard and other ERP/public pages retain their structure.

## Legacy reconciliation boundaries

No bulk repair runs in migration/startup. For linked approved students, “Fill
missing admission details” copies only NULL phone/date/batch from known source
records. Repeating it is a no-op. For approved admissions missing a student link,
“Review unlinked legacy admissions” requires an existing registered Student-role
account, valid programme/cycle and no conflicting admission/enrollment. It reuses
an existing student/enrollment number, or creates only the missing profile from
that existing account. It does not change credentials, activation state, approval
timestamps or enqueue email. Reasons/actors are audited; repeated links are safe.

Admissions without an existing registered account are flagged for separate review;
they are not silently provisioned by reconciliation. The existing explicit secure
legacy enrollment action remains available under its existing checks. Do not
reapprove applications or use demo seeding to repair production records.

## Verification

- Baseline: 168 Python tests passed. Final full suite: **199 passed** (31 new student/migration cases); two non-failing deprecation warnings. Both existing JavaScript workflow suites passed.
- New isolated tests cover profiles, validators, duplicate identifiers, enrollment
  number collisions, roll uniqueness, stale versions, transitions, verification,
  immutable audit, filtered/paginated lists, restricted exports, self ownership,
  Faculty scope, mass assignment, CSRF, throttles and legacy linking.
- Existing admissions, activation, public email and academic tests remain included.
- Populated SQLite **and MySQL 8.4** 0015→0016 upgrades preserve identifiers,
  credential hashes and admission links; repeated upgrades succeed.
- Production image tests use verified MySQL TLS, 512 MB web RAM/0.1 CPU, and
  disposable databases. They exercise new APIs, original approval/activation,
  role/CSRF rules, encrypted outbox and restart. HTTPS email transport is mocked;
  no real email is sent.
- Real headless Chrome exercises actual forms/APIs against temporary SQLite:
  Admin search/pagination/edit/verification/export, network failure recovery,
  XSS-safe names, modal Escape, Student contact persistence/completion, Faculty
  scope/privacy and desktop/tablet/mobile overflow checks. Synthetic identities
  are used in all screenshots under `design/verification/student-management-*`.
- Public admission/contact JavaScript checks, dependency integrity, Python/JS
  syntax, YAML and private-value scans are part of final validation.

Optional browser tooling is separate from runtime dependencies:

```zsh
.venv/bin/python -m pip install -r requirements-browser.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python -m scripts.verify_student_browser
```

On this Mac the existing Chrome can be used without downloading a browser. CI
installs the optional test tooling/browser and uploads only synthetic screenshots.
The Docker application image contains no Playwright or browser-test dependencies.

## Release, precautions and recovery

**No Render variables or production secrets need changing for this module.**
Brevo settings, public recipient policy, encryption key, TLS CA, hosted URL and
outbox remain intact. No new production students or email retries are necessary
for verification.

1. Obtain a recent private encrypted Aiven backup/snapshot and preserve the email
   encryption key separately. Check database size/headroom and reviewed legacy
   invalid-semester count before deployment. The migration deliberately stops if
   an existing semester is below 1; it does not guess corrections.
2. Review the diff, new files and ignored private files. Run:
   `.venv/bin/pytest -q`, both existing JS tests, the optional browser check,
   `docker build -t nexora-student-test .`, and
   `.venv/bin/python -m scripts.verify_render_image --image nexora-student-test`.
   These checks use isolated fixtures/containers, not Aiven or local MySQL.
3. Only after the user says **“Commit and deploy Nexora”**, stage reviewed source,
   tests, migration and documentation, commit descriptively and push main without
   force. Wait for GitHub Actions. Render auto-deploy should use CI checksPass.
4. Render's existing `python -m app.runtime render-web` runs migration 0016 under
   its MySQL advisory lock. Do not also run a competing migration or seed process.
   MySQL DDL may lock/rebuild internally and is not fully transactional; choose a
   quiet period and watch startup logs/health. The migration uses additive native
   ALTER operations, not table dropping/recreation on MySQL.
5. Verify /api/health, existing Admin login, Student listing/counts and unchanged
   enrollment numbers. Review consenting existing profiles read-only, then normal
   authorized edits if needed. Do not submit synthetic production applications,
   create fake production accounts or retry historical email jobs.
6. On a migration failure, stop repeated deployment attempts and inspect revision,
   schema and sanitized error evidence. Partial MySQL DDL is possible; 0016 checks
   for existing columns/indexes/constraints for a reviewed forward retry. Do not
   reset, reseed, stamp past errors or downgrade. Additions are compatible with the
   previous core columns, so application rollback can retain the new schema; review
   the actual failed state before choosing rollback or forward repair. Restoring a
   database backup requires separate explicit authorization.

Remaining limits: faculty scope has no cohort/section assignment model; registered
email changes need a separate verified workflow; terminal-state re-enrollment is
not automated; legacy historical names/dates are not inferred; private document
uploads and bulk identity repair are deliberately absent. Aiven storage and audit
volume need operational monitoring. Free-host sleep/email-delay limits remain.

## File map and review artifacts

New implementation: `app/student_schemas.py`, `app/student_service.py`,
`app/student_management.py`, `migrations/versions/0016_student_management.py`,
`frontend/js/student-management.js`.

Integration changes: `app/models.py`, `app/database.py`, `app/main.py`,
`app/academics.py`, `app/admission_service.py`, `frontend/staff.html`,
`frontend/student.html`, `frontend/js/staff.js`, `frontend/js/student.js`,
`frontend/css/erp.css`.

Verification/release files: `tests/test_student_management.py`,
`tests/test_student_migration.py`, `scripts/verify_student_browser.py`,
`scripts/verify_render_image.py`, `requirements-browser.txt`,
`.github/workflows/tests.yml`, `README.md`, `IMPLEMENTATION_CHECKLIST.md`, and
this guide. Runtime dependencies and Render/Brevo/Aiven configuration are unchanged.

Synthetic screenshots are ignored by Git and available locally:

- `design/verification/student-management-admin-desktop.png`
- `design/verification/student-management-admin-tablet.png`
- `design/verification/student-management-admin-mobile.png`
- `design/verification/student-management-admin-profile-desktop.png`
- `design/verification/student-management-admin-profile-mobile.png`
- `design/verification/student-management-student-profile-desktop.png`
- `design/verification/student-management-student-profile-mobile.png`
- `design/verification/student-management-faculty-directory-desktop.png`
- `design/verification/student-management-faculty-directory-mobile.png`
- `design/verification/student-management-faculty-profile-desktop.png`

The browser check report is `design/verification/student-management-browser.json`.
The layout reuses Nexora's navy header, compact navigation, blue table headers,
bordered academic panels and existing form styles. It retains the Student
Dashboard's four-panel arrangement; these changes concern the separate management
and profile pages. Screenshots contain temporary SYNTHETIC identities only.
