# Implementation checklist

- [x] Inspect Phase 1 and AGENTS.md; preserve FastAPI/MySQL/vanilla frontend.
- [x] Verify Apple Silicon .venv and dependencies; add Alembic.
- [x] Verify private configuration and MySQL connection without printing secrets.
- [x] Initialize verified empty database via migrations and opt-in seed.
- [x] Fix .test demo login email validation.
- [x] Run server and verify health, three role logins/dashboards, forbidden access and logout on MySQL.
- [x] Add isolated automated backend/permission/migration tests (8 passing).
- [x] Add public applications, admin review, atomic enrollment and audit fields.
- [x] Add public form and admin review/enrollment UI.
- [x] Verify admission-to-student-login workflow on MySQL; duplicate enrollment denied.
- [ ] Browser visual/E2E checks.
- [ ] Admissions intake policy, uploads, enquiries, pagination, account delivery/reset.
- [ ] Remaining academic administration and Phases 3–7.

No destructive database reset or downgrade was performed. Seed and live-test identities are fake.

## Reference design implementation
- [x] Stage 1: Homepage, About, four-course catalogue, four course details and Contact.
- [x] Original Nexora branding and labelled conceptual SVG campus art.
- [x] Contact API, additive enquiry migration and admin-only read API.
- [x] Preserve homepage login/admissions and all portal APIs/models/data.
- [x] 17 automated tests and live HTTP page/link/contact checks.
- [ ] Browser visual/mobile review (computer-use permissions unavailable).
- [ ] Stage 2: Dedicated Login and simplified Admissions design; await Stage 1 review.
- [ ] Stage 3: Student, Faculty and Admin portal design.
- [ ] Stage 4: Floating Nexora Assistant.

## Strict reference revision (current)
- [x] Re-inspect all current references and map all pages in `design/VISUAL_SPECIFICATION.md`.
- [x] Replace the student welcome/KPI view with the four academic panels and compact ERP header.
- [x] Connect all ten student views to session-scoped academic APIs.
- [x] Add faculty attendance/marks workflows and admin configuration/review forms.
- [x] Separate login/admissions; persist public catalogue/contact configuration in MySQL.
- [x] Add public FAQ and read-only authorized academic assistant.
- [x] Add explicit exam-entry authorization and protected hall-ticket/result PDFs.
- [x] 28 backend tests; Node syntax checks; live MySQL workflow and public route checks.
- [x] Render and inspect synthetic assessment/hall-ticket PDFs.
- [ ] Browser screenshots and iterative visual comparison (no connected browser; Brave attachment timed out).
- [ ] Institutional GPA policy, semester marksheets, account editing/reset, corrections, cohort/year model and advanced workflows.

See `design/STAGE_REPORT.md` for page coverage, endpoints, files, verified behavior and precise remaining gaps. Earlier stage entries are historical, not a claim that missing workflows are complete.


## Programme content and imagery revision
- [x] Campus building and entrance gate with realistic NEXORA signage on the homepage.
- [x] Distinct About/BCA/MCA/B.Sc. IT/M.Sc. IT images, locally stored WebP/mobile variants and alt text.
- [x] Full MySQL-backed programme content and admin editor; explicit verified curriculum/eligibility controls.
- [x] Preserve legacy programmes/applications, custom overviews and enrollment permissions in migration 0007.
- [x] Apply Now selects and submits the correct course for all four choices, including unlinked courses.
- [x] 38 backend tests, dependency-free JS selection test and live MySQL course/editor/application checks.
- [ ] Browser visual review blocked by macOS screen-capture permission (-3801).
- [ ] Institutional durations/syllabus/eligibility for unspecified fields require admin confirmation.


## Compact public-page revision
- [x] Remove homepage academic-highlight blocks and visible AI-image labels.
- [x] Short programme view: image, brief introduction, duration, fees and Apply Now.
- [x] Optional admin-configured fee summary via non-destructive migration 0008.
- [x] Preserve all detailed course data and correct admissions selection; 39 tests pass.


## Official-reference programme content
- [x] Audit existing course records and research the official listing for the four requested degrees only.
- [x] Keep source fees/intake/qualifications internal and preserve billing-period uncertainty.
- [x] Record user approval and publish adopted Nexora durations, Honours and eligibility through migration 0010.
- [x] Retain original descriptions, indicative learning areas/careers and approved UI.
- [x] Add independent admin fee approval/period controls; keep unapproved values private.
- [x] 41 tests, JavaScript course-selection checks and read-only live MySQL page/link verification.


## Indicative fees / About / Contact completion
- [x] Store/publish four approved indicative INR tuition amounts with no assumed billing period.
- [x] Admin fee controls distinguish indicative and finalized prices; no automatic student dues.
- [x] Expanded About: 177-word introduction, vision/mission, approach, database-driven programmes, development and Admissions CTA.
- [x] Configurable fictional contact address, placeholder email and hours; no invented phone/map.
- [x] Inquiry phone/subject fields, validation, MySQL persistence and admin review status with CSRF.
- [x] Preserve existing records/messages and custom nonblank contact settings through migration 0011.
- [x] 48 tests and live MySQL page/fee/contact-review/link/image checks.
- [ ] Browser screenshots/mobile visual review: no connected browser available.


## Public wording cleanup
- [x] Bharuch campus address and removal of explanatory contact/catalogue notes.
- [x] Clean “Tuition fees” captions without provisional wording.
- [x] 49 tests plus live public-page checks.
- [x] User approved per academic year; migration 0013 updates all four public fee periods without changing amounts or student dues.

## Phase 2A — interconnected admissions and email

- [x] Audit/reuse existing admissions, users/students, session auth, public forms and ERP UI.
- [x] Non-destructive, resumable 0014 migration; frozen initial schema and preserved legacy history/enrollments.
- [x] User-approved 0015 programme links: BCA/B.Sc. IT six semesters, MCA/M.Sc. IT four.
- [x] Four-field MySQL-backed application options, normalization, references/cycles, idempotency and repeat policy.
- [x] Admin counts/search/status/programme/date/cycle filters, pagination, details, decisions/history/email states.
- [x] Atomic approval/account/profile/enrollment/Student ID/token/outbox; conflict rollback and concurrent approval verification.
- [x] Pending activation, Argon2id setup, expiring hashed single-use links, limited resend, ID/email login and reset/session revocation.
- [x] Rejection history and separate private/applicant-facing notes; no account for rejection, no automatic fee obligations.
- [x] Inquiry notifications, idempotency, search/filter/statuses and internal note history.
- [x] Encrypted durable outbox, eight HTML/plain templates, capture default, STARTTLS SMTP adapter, retries/leases/fencing/recovery/admin retry.
- [x] Public/auth database rate limits, origin checks, existing CSRF/roles/ownership and input-safe errors.
- [x] 73 backend tests; two public-form JS behavior tests, JS syntax and dependency checks.
- [x] Actual MySQL concurrency, four activations/logins, capture worker, reset/rejection, role and inquiry checks; synthetic records retained.
- [x] Updated example configuration, worker/Gmail runbook, manual testing and Phase 2A report.
- [ ] Actual Gmail connection/inbox delivery: user chose capture and no SMTP credentials are configured.
- [ ] Browser/mobile/accessibility and visual screenshots: no connected browser, native capture permission unavailable.
- [ ] Optional independent MySQL history triggers: app guards tested; DBA installation requires privileges unavailable to app user.

## Railway deployment preparation (no deployment performed)

- [x] Audit startup, static routing, DB/migrations, auth/CSRF, outbox, ignores and release controls.
- [x] Non-root Docker image, tested dependency snapshot, PORT-aware existing ASGI entry point and separate worker command.
- [x] MySQL component-variable support, safe URL encoding and parameter hiding; no data transfer.
- [x] Explicit locked migration runner; no new schema changes or automatic seed/startup migration.
- [x] Production fail-closed checks, canonical HTTPS links, Secure cookies, trusted hosts and Railway edge identity.
- [x] Same-origin CSRF/roles retained, request limits/security headers and privacy-safe request logging.
- [x] Shared encryption-key requirement, recipient allowlist, persistent capture instructions and global SMTP budget.
- [x] Guarded interactive admin bootstrap; development seed refused in production, unique per-tester passwords documented.
- [x] Expanded git/docker excludes and configuration templates; no credentials/default admin published.
- [x] CI without deployment credentials/jobs: tests, disposable MySQL 8.4, migration preservation and Docker HTTP checks.
- [x] Exact private GitHub/manual Railway release/migration/acceptance/rollback instructions in docs/RAILWAY_DEPLOYMENT.md.
- [x] 96 backend tests, JS behavior/syntax, workflow parsing, dependency integrity and read-only local MySQL/public-route smoke checks passed.
- [ ] Run Docker build locally or require green GitHub Actions: local Docker daemon is not running.
- [x] Green GitHub Actions on the private repository's initial main commit: tests, fresh/repeated MySQL 8.4 migrations, Linux Docker build and HTTP/assets verified. This resolves the preceding CI/build gate; local Docker remains unavailable.
- [x] Initial Git push audited: private repository confirmed empty, 118 source files scanned, secrets/private artifacts excluded, no force-push and no Railway deployment.
- [ ] User creates private repository/new Railway test services and configures domain/variables/SMTP-eligible plan.
- [ ] Verify fresh MySQL migrations and application image on hosted Linux; no local records imported.
- [ ] Bootstrap private accounts and run live HTTPS, browser, role, mail/recovery and persistence acceptance tests before sharing.

## Render Free / Aiven Free production-mode test preparation

- [x] Inspect existing configuration and official Render/Aiven/Brevo limits; preserve local data, schemas, auth and Railway/local SMTP.
- [x] Validated Render metadata/canonical HTTPS/hosts, conservative proxy identity and explicit trusted-network traversal.
- [x] Required verified Aiven CA/hostname/TLS 1.2+, bounded connection pool and MySQL 8/encryption startup check.
- [x] Brevo HTTPS transport with encrypted durable jobs, HTML/plain templates, idempotency key, sanitized retries, recipient and hourly/daily budgets.
- [x] Request/startup-triggered single-flight bounded drains; no permanent keepalive loop, public cron endpoint, paid worker or delivery guarantee.
- [x] Locked migration startup and one-time Argon2id-hash admin bootstrap; no account overwrite or public bootstrap endpoint.
- [x] Free Render Blueprint, exact environment template, setup/backup/limits guide and retained Railway Docker default.
- [x] 132 backend tests and local Docker build/production MySQL TLS + admission/activation/role/restart integration checks passed.
- [x] CI updated for isolated production-image tests; no deployment, paid resource or local MySQL modification.
- [x] User approved committing/pushing on 29 October 2026; repeat secret/history scans, compatibility checks and full local suite passed before publication.
- [ ] Live deployment gate: verify the approved main commit's GitHub Actions result before creating/deploying services.
- [ ] Actual Aiven/Brevo/Render configuration, sender approval, real email delivery and live HTTPS/browser acceptance checks.
- [x] Added value-free startup exception locations and stage diagnostics with regression tests after the first hosted TypeError report.
- [ ] Identify hosted TypeError from safe failing-call evidence; original image passes disposable MySQL production integration. No fix to the underlying hosted exception is claimed yet.

- [x] Public transactional recipient policy with saved-record authorization, optional staging allowlist, retry audit and unknown-recipient security regression tests.
- [ ] Confirm hosted public policy, actual Brevo acceptance/mailbox delivery and one retry of the existing failed activation email.
- [x] Public email release verification: 148 pytest tests, both JS suites, Docker build, production verified-TLS/startup/restart integration and mocked HTTPS delivery without an allowlist passed.

- [x] Brevo key-format validation and Admin-only, CSRF-protected, rate-limited account/sender probes; no mail sends or automatic drains from the check endpoint. 168 regression tests pass.
- [ ] Live replacement of rejected Brevo credential and authenticated sender verification; no provider acceptance/inbox delivery claimed.


## Student management — 11 November 2026 (unpublished)
- [x] Discovery: verified 168-test baseline, existing identifiers, admission/activation flow, academic role scopes and Alembic conventions.
- [x] Additive migration 0016: optional student metadata, database constraints/indexes, versioning, student audit; existing identity data retained.
- [x] Admin directory/detail, filters/sort/pagination, correction/verification/lifecycle controls, counts, CSV and history.
- [x] Owned Student contact editing and assignment-scoped Faculty academic directory.
- [x] Explicit, idempotent legacy reconciliation; no bulk repairs, duplicate credentials, account resets or email retries.
- [x] Browser checks with synthetic data at desktop/tablet/mobile sizes; profile persistence, errors, XSS, CSV, keyboard Escape, privacy and screenshots.
- [x] Docker build and production-mode MySQL/TLS/admissions/student API/restart checks; populated 0015→0016 MySQL upgrade preserves legacy identity/admission data.
- [ ] Release only after explicit “Commit and deploy Nexora”; hosted database migration/live acceptance remain pending by design.
- [x] Final validation: 199 Python tests (168 baseline + 31 new), public JS suites, actual Chrome workflows, Docker image, isolated MySQL migration/security integration, syntax/YAML/dependency checks and changed/new-file private-value audit passed.
