# Nexora College Management System

Nexora uses vanilla HTML/CSS/JavaScript, FastAPI, SQLAlchemy and MySQL 8 with PyMySQL. Session authentication, role checks, migrations, admissions and the academic workflows described below are implemented. The existing site is hosted on Render with Aiven MySQL. New student-management work described below is prepared locally and has not been published.

## Render Free + Aiven Free preparation

The [Render Free guide](docs/RENDER_FREE_DEPLOYMENT.md), `.env.render.example` and `render.yaml` define a production-mode test deployment: one Free web service, a separate Aiven MySQL Free database with verified TLS, Brevo HTTPS email, and bounded opportunistic outbox processing. No paid worker/disk is required or provisioned. Gmail SMTP and Railway support remain available.

Render's command is `python -m app.runtime render-web`. It validates platform metadata/security/TLS, runs locked non-destructive migrations and performs a one-time private admin bootstrap from an Argon2id hash before opening the listener. Repeated starts preserve changed passwords and existing records. Exact host/canonical URLs default to Render's own metadata; no development-mode bypass or fake Railway flags are used.

The current student-management release notes and migration precautions are in
[Student Management](docs/STUDENT_MANAGEMENT.md). Its new additive migration is
0016; the deployed site must not be assumed to include this working-tree module.
Do not commit, push or deploy it until the user explicitly says **“Commit and deploy Nexora.”**

Email can be delayed while Render sleeps or until another real request triggers a batch; provider acceptance is not proof of inbox delivery. Brevo Free sender approval/rewriting and daily quotas, Aiven inactivity/storage limits and encrypted backup requirements are documented in the guide. Provider acceptance/inbox delivery and free-host availability must still be verified independently for each release. The older Railway/manual-release instructions below are a retained alternative; the Render configuration uses tested automatic updates from `main` after CI passes.

## Railway hosted test preparation

See [the audit and exact GitHub/Railway runbook](docs/RAILWAY_DEPLOYMENT.md) and `.env.production.example`. No repository/account/hosting change or deployment has been performed. Local MySQL data and private `.env` remain separate and must not be uploaded.

The Docker image uses `python -m app.runtime web` (`app.main:app`, `0.0.0.0`, Railway's `PORT`) and a separate `python -m app.runtime worker` service. Run `python -m app.migrate` **only as the web pre-deploy command**, not per replica or worker. It acquires a MySQL advisory lock and never seeds accounts. Production requires HTTPS, exact trusted hosts, secure cookies, Railway proxy settings and the same new secret encryption key on web/worker. No cross-origin frontend or CORS wildcard is needed.

Gmail SMTP requires Railway **Pro or higher**; Free/Trial/Hobby block SMTP. Capture testing needs a private worker volume. Set EMAIL_RECIPIENT_POLICY=public for transactional emails bound to saved applications/accounts, or allowlist for strict staging. Per-IP/site-wide form limits and hourly/daily email budgets remain enforced. Use the interactive first-admin bootstrap, individual faculty passwords and student activation; never upload `.demo-password` or run local demo seeding on Railway.

GitHub Actions tests code, isolated MySQL migrations, Linux Docker build and HTTP/static assets; it contains **no deploy job/token**. Keep Railway autodeploy disabled on both services and manually release only reviewed green commits. A successful CI build and live Railway/browser/email acceptance tests are still required; the local Docker daemon is unavailable. See the runbook's blockers before proceeding.

Deployment-preparation verification: **96 backend tests pass** (one existing Starlette/httpx deprecation warning), both public-form JS behavior checks pass, all frontend JS/Python syntax checks pass, workflow YAML parses and dependency integrity passes. Docker/CI/hosted execution remain pending; no account or cloud change was made.

GitHub verification update, 28 October 2026: the project is now in the private repository [vedpatel311/nexora-college-management](https://github.com/vedpatel311/nexora-college-management), on `main`. The initial [GitHub Actions run](https://github.com/vedpatel311/nexora-college-management/actions/runs/40736165405) passed backend/JS tests, fresh and repeated MySQL 8.4 migrations, the Linux Docker image build and HTTP/static-asset smoke checks. The earlier CI/image-build pending items are resolved by that run; local Docker remains unavailable. Railway services, hosted data and live website acceptance tests have not been created or run. Private-file exclusions and the initially empty Git history were audited before the first push; local credentials/data were not uploaded.

## Run on macOS zsh

Use the existing `.venv` and private `.env`. Do not overwrite `.env` or paste its contents into chat/logs.

```zsh
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m app.check_setup
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If port 8000 is occupied, use `--port 8002`. The current reference revision was verified at **http://127.0.0.1:8002**.

`DATABASE_URL` must privately configure `mysql+pymysql`, your existing `nexora` user, local MySQL host and `nexora_cms` database. URL-encode password special characters. The safe setup check prints configuration matches/connection status, not connection strings. `.env`, `.demo-password`, virtual environments and generated database files are ignored. Change weak local passwords privately. Production requires HTTPS/secure cookies and additional security work below.

Windows: create/activate `.venv` using `py -m venv .venv` and `.\.venv\Scripts\Activate.ps1`, install the same requirements and run the same Python modules. Create `.env` from the example only if it does not already exist. `mysql_setup.sql` is for initial setup by a database administrator, not a reset script.

## Demo logins

Open `/login`, select a role and enter one of:

- Admin: `admin@nexora.test`
- Faculty: `faculty@nexora.test`
- Student: `student@nexora.test`

On this Mac their password is in the ignored `.demo-password` file with owner-only permissions. Open it privately in VS Code. Never put passwords in screenshots, reports or source control. Role selection is validated by the server; it does not grant permissions.

For a **fresh local demo database only**, set `DEMO_PASSWORD` privately in the current terminal (at least 12 characters), run `python -m app.seed`, then unset it. Seeding runs Alembic and refuses to add demo users to a database that already has users. It never resets existing credentials/data. Normal schema evolution uses `python -m alembic upgrade head`. Downgrades that would destroy records are deliberately disabled.

## Public website

Routes: `/`, `/about`, `/courses`, `/courses/bca`, `/courses/mca`, `/courses/bsc-it`, `/courses/msc-it`, `/contact`, `/login`, `/admissions`. Login and admissions are separate pages; old `/#login` and `/#admissions` links redirect. Course links carry selection through to admissions.

The four public courses are stored in `public_courses`: BCA, MCA, B.Sc. IT and M.Sc. IT. Migration 0015 links their regular academic programmes using the user's approved counts: BCA/B.Sc. IT six semesters, MCA/M.Sc. IT four. Existing links and academic records are preserved. Unlinked courses can receive applications but cannot be enrolled until configured. Admins can open/close each course's applications. Legacy programme-ID clients remain supported.

The Contact form persists enquiries and returns a reference. Contact details are admin-configured. Acknowledgments and admin notifications use the durable outbox; capture mode records them privately without transmission. Local generated imagery shows NEXORA signage with distinct About/programme assets. Provenance is recorded in `frontend/images/ASSET_SOURCES.md`; these are illustrative assets, not verified facility photographs. No other university's identity or student information is reused.

## Student portal

`/portal` resolves the signed-in role; `/portal/student` uses the full-width ERP header and exact four-panel order:

1. Time Table (today's scheduled lectures)
2. Lecture Gross Attendance
3. Fees Details
4. University Result

The two-column desktop layout stacks on mobile. Navigation opens separate Profile, Subjects, Timetable, Attendance, Fees, Exams, Results, Notices and Downloads pages. Reads always use the authenticated student's record; callers cannot select a different student. Timetables/subjects/exams use programme/semester scope; attendance, fees and results use direct student ownership. Only published exams/results are visible. Attendance percentages exclude unrecorded lectures. Empty states reflect the database, with errors distinguished from no records.

The University Result table currently shows published assessment statements. SGPA/CGPA and consolidated semester marksheets require institutional credits, assessment weights, grading thresholds/points, pass and repeat-attempt policy. No rules or GPA values are invented. Downloads include published assessment PDFs and explicitly admin-authorized hall tickets. Both recheck ownership/publication on every download and use private/no-store responses.

## Faculty and admin portals

Faculty: assigned subjects, timetable, class rosters, attendance entry, draft marks, submission status and targeted notices. All academic writes require session/CSRF, active subject assignment and class roster membership. Attendance additionally checks the lecture belongs to the faculty member and is not in the future. Recorded attendance cannot be silently overwritten. Submitted/published marks are locked against faculty edits.

Admin: live counts; admissions review/approval/rejection/enrollment; student listing; faculty account creation/listing; programme semester counts; subject and assignment configuration; dated lecture scheduling; attendance oversight; exam creation with draft/published visibility; hall-ticket authorization; assessment maxima/pass-mark configuration; submitted marks review/publication; fees issue/verification; notices; contact enquiries; public course/contact configuration. Dense forms and searchable displayed-record tables replace the earlier welcome/KPI portal design. Student creation remains linked to approved admissions to avoid disconnected accounts.

Enrollment, attendance batches, marks and fee verification use transactional writes and database constraints. Enrollment prevents duplicate account/student creation and preserves reviewer/enroller identity and timestamps. Fees remain due until an authorized admin records evidence/confirmation; opening a payment link/QR never updates payment status. Hall tickets require a published schedule, matching student class and explicit admin authorization.

Admissions now track cycles and immutable decision history, with account activation/reset and server-side pagination. Academic queries still use programme + semester; cohort-aware academic scheduling remains unfinished, alongside academic correction/reopening, supplementary attempts and promotion/electives. Student profile/contact editing is now implemented in the unpublished module below. Lecture scheduling checks faculty/room overlap, not all class/cohort conflicts.

## Nexora Assistant

A compact floating interface provides suggested questions and text input. Public answers use configured course/contact information and admissions/login instructions. Students may ask about **my attendance**, **my fees**, **my subjects** or **my results**. These use the same owned read-only queries and require session + CSRF. Faculty may ask about **my subjects**. The deterministic assistant uses no external model, invented academic figures or client API keys.

## API reference

Local OpenAPI: `/docs`. Health: `/api/health`.

Existing contracts remain: `/api/auth/login`, `/api/auth/me`, `/api/auth/logout`, `/api/dashboard/{role}`, `/api/programmes`, `/api/admissions`, `/api/admin/admissions` and review/enrollment actions, `/api/enquiries`, `/api/admin/enquiries`.

New families: `/api/student/*`, `/api/faculty/*`, `/api/admin/records/{section}` and academic creation/review actions, `/api/courses`, `/api/site-contact`, `/api/admin/courses/{id}`, `/api/admin/site-contact`, `/api/assistant`. Use `X-CSRF-Token` from `/api/auth/me` for authenticated writes. Public FAQ requests need no authentication; academic assistant questions do.

## Verification and visual status

```zsh
python -m pytest -q
python -m pip check
```

The backend suite uses isolated SQLite databases and covers existing academic workflows plus admission decisions, activation/reset, ownership/roles, CSRF, migrations, durable capture, mocked SMTP and retries. See the current Phase 2A report below for results and separate live MySQL concurrency evidence. One Starlette/httpx deprecation warning remains. JS files pass Node syntax checks.

Live MySQL checks exercised admissions through enrollment, faculty attendance/marks, student academic reads, admin publication/fee verification, hall-ticket authorization/download, notices, exams, three role logins/logout and assistant answers. Public checks passed for page URLs/linked routes/assets and the four database-backed courses. Labelled synthetic records remain for audit; no existing records were reset/deleted.

Optional repeatable live check (adds labelled synthetic records):

```zsh
python -m scripts.verify_student_workflow
```

This expects the app on port 8002 and the ignored private `.demo-password`. Every run creates a separate synthetic class and faculty account. It never deletes records or displays passwords.

**Browser screenshots and visual comparisons are not complete.** No connected browser was available and attaching to Brave timed out. Do not treat HTTP/syntax tests as proof of browser behavior or pixel fidelity. Synthetic result/hall-ticket PDFs were rasterized and visually inspected. See `design/VISUAL_SPECIFICATION.md`, `design/STAGE_REPORT.md` and `design/verification/README.md` for references, files, endpoint coverage, viewport targets, evidence and remaining differences.

## Deployment boundary

Before deployment: configure HTTPS and `SESSION_SECURE=true`, restrict trusted hosts, configure proxy-aware rate-limit identity, session/rate-bucket retention, institutional academic policy and cohort modeling, browser/accessibility checks, backup/restore verification and security review. Public forms/login now have database-backed limits and account recovery. Demo accounts must never be used in production.


## Programme pages and image update

Programme detail pages now render a compact MySQL-backed view: a short introduction, configured duration, optional verified fee summary and Apply Now beside the course image. Detailed learning/curriculum/career content remains stored and editable but is not displayed on these pages. No page depends on JavaScript to obtain its primary course content. Suggested academic topics are explicitly indicative, not official semester allocations.

Under Admin → Public Course Information, select a course to load and edit its existing values. Learning areas, project possibilities and career paths accept one item per line. Curriculum and eligibility text are not publicly exposed until the administrator explicitly marks them verified. Image choices are existing local WebP assets, not external URLs. Edits record the administrator and update time; omitted fields from older API clients are preserved.

Migration `0007` adds content fields and course-first application support without resetting the database. Existing custom overviews and records are preserved. Course-first applications retain `public_course_id`; a null academic programme indicates that configuration is still required before enrollment, not that an arbitrary default course should be selected.

Additional checks:

```zsh
node tests/test_admissions_selection.mjs
python -m scripts.verify_public_courses
```

The live verification expects port 8002 and adds four labelled synthetic applications. It also checks protected editor persistence by saving existing values unchanged. See `design/verification/COURSE_CONTENT_REPORT.md` for evidence/limits and `frontend/images/ASSET_SOURCES.md` for local assets and generation prompts. Browser capture remains blocked by macOS screen-capture permission (ScreenCaptureKit/TCC -3801).


Latest public-page simplification: removed the four homepage highlight blocks and all visible AI-image captions/footer labels at the user's request. Image provenance remains in `frontend/images/ASSET_SOURCES.md`. Programme pages display only a brief introduction, duration, fees and Apply Now. Configure a real fee label (including its period) in Admin → Public Course Information; unconfigured fees say “Contact admissions”. Migration `0008` adds the nullable `fee_summary` field without changing existing records. 39 backend tests pass.


## Approved programme information

CHARUSAT's official listing was reviewed as an internal reference for only BCA, MCA, B.Sc. IT and M.Sc. IT. Source fees, intake and qualifications are retained in `design/research/charusat-programmes-2026-10-28.json`; those notes are outside the public assets tree. The user explicitly approved Nexora adopting the researched durations, optional Honours routes and eligibility rules. Migration 0010 stores those decisions in the editable public programme records without changing academic programme semesters or enrollment history. Fees and intake were not approved at that stage. The later indicative-fee approval is described below; intake remains unpublished.

The public programme pages now show an original overview, degree level/duration, approved optional Honours, eligibility, indicative learning areas and possible career paths using the existing compact website components. They do not claim an official semester syllabus or guarantee employment. Apply Now retains the exact course selection.

Migration 0009 requires an explicit Nexora fee label, billing period and admin approval before any tuition value is public. Admin → Public Course Information now includes separate fee and Honours publication decisions. Draft fees/periods are hidden in public HTML and API responses; changing a fee without explicit reapproval removes it from publication. Admins retain access to drafts. See `design/research/NEXORA_CONTENT_AUDIT.md` for the pre-change audit and approval record. 41 backend tests and live MySQL page checks pass.


## Indicative fees, About and Contact

Migration `0011` adopts the user's fictional indicative tuition amounts: BCA ₹80,000; MCA ₹1,40,000; B.Sc. IT ₹75,000; M.Sc. IT ₹1,00,000. Numeric amounts are stored in `public_courses.tuition_amount_inr` and labelled **Indicative tuition** on Courses and Course Details. No annual/semester period is assumed; the page says **Billing period to be confirmed** when unset. These are adopted demo values, not verified charges at a real Nexora institution. They never create student dues or payment records automatically.

Admin → Public Course Information manages the INR amount, indicative/finalized state, publication approval and optional billing period. A finalized fee requires an explicit billing period; an approved indicative fee may be published without one. Edits withdraw publication unless explicitly reapproved. Legacy fee labels remain supported and preserved.

About now contains a 177-word college introduction, vision, mission, academic approach, database-driven programme cards, practical-learning/student-development information and an Admissions action. Existing generated images are used with accurate illustrative descriptions; no accreditation, rankings or placement guarantees are claimed.

Contact renders backend-configured details: fictional address **Knowledge Park, Anand, Gujarat, India**, placeholder **admissions@nexora.example**, and **Monday–Saturday, 9 AM–5 PM**. No phone number or map pin is invented. The visible note identifies the fictional address and placeholder email. Admin → Contact Configuration can edit the details/note. Existing nonblank custom settings are preserved when migration defaults are installed.

The inquiry form accepts name, email, optional phone, subject and message, validates inputs and stores them in MySQL. Admin → Contact Enquiries displays them and supports **Mark Reviewed** with reviewer/time. `POST /api/admin/enquiries/{id}/review` requires admin session + CSRF. Older name/email/message clients remain compatible; missing phone/subject fields remain null on historical records. No automatic email is sent.

Validation: **48 pytest tests pass**, JS syntax and course-selection checks pass, and live MySQL/HTTP checks cover all four displayed fee amounts, About content, Contact validation/storage/admin review and navigation/local image assets. One labelled synthetic inquiry was retained. Existing records/messages were preserved, and student fee-record counts did not increase. Run `python -m scripts.verify_public_completion` against port 8002 to repeat the live check (creates one synthetic inquiry). See `design/verification/public-completion-report.json` and `PUBLIC_COMPLETION_REPORT.md`. No connected browser is available, so browser screenshot/mobile visual review remains outstanding.

Contact form behavior can also be checked without browser dependencies using `node tests/test_contact_form.mjs`; it verifies submitted fields, loading/disabled state, reference confirmation, server errors and network errors.


## Public wording cleanup
Migration 0012 changes the contact address to Knowledge Park, Bharuch, Gujarat, India and clears the configured explanatory contact note. Public fee captions now read “Tuition fees”; provisional-fee/billing-period explanatory text and the catalogue disclaimer have been removed. Student payment records are unchanged. A per-year or per-semester basis still requires the user's explicit choice; no period is guessed. 49 tests and live public-wording checks pass.


## Confirmed annual tuition basis
The user explicitly selected **Per academic year** for all four displayed amounts. Migration 0013 sets that period for BCA ₹80,000, MCA ₹1,40,000, B.Sc. IT ₹75,000 and M.Sc. IT ₹1,00,000, with the public label “Tuition fees”. Earlier notes about an unconfirmed billing period are historical. No amount or student payment obligation is changed.

## Phase 2A: admissions, activation and durable email

Applications now progress through admin decision → automatic enrollment/Student ID → secure password activation → existing Student Portal. Admin Admissions has database search, filters, pagination, history and email states. Contact inquiries have Open/In Progress/Resolved states and notes. Admin navigation includes Email Outbox, Notifications and Admission Cycles. Student ID and email both work at Login; Forgot Password uses secure single-use links.

The local database is migrated to **0015** without resets. Regular academic routes use the approved six semesters for BCA/B.Sc. IT and four for MCA/M.Sc. IT. Website fees do not create student obligations. Application retries are idempotent; changing an existing same-email application in the same cycle requires contacting admissions instead of silently replacing it.

Email remains **capture-only**, as requested. Run `python -m app.email_worker --poll 5` in a second activated terminal. The worker writes private `.local/mail-capture/*.eml` files; SENT/capture means recorded locally, not sent. Preserve the private `.local/mail.key` with backups. Configure PUBLIC_BASE_URL to match the app's port. Capture jobs remain capture when SMTP is later enabled.

**73 backend tests pass**, plus both public-form JavaScript behavior tests, all JS syntax checks and dependency integrity. Actual MySQL tests verified concurrent submissions/approvals, unique accounts/enrollments, captured activation, Student ID/email login, role isolation, reset/rejection and inquiry history. Labeled synthetic test records were retained. One Starlette/httpx deprecation warning remains.

See [the Phase 2A report](design/PHASE2A_REPORT.md) for files, migrations, endpoints, eight email templates, local Gmail setup, worker commands, manual verification and limits. Live Gmail connectivity/delivery and browser visual verification remain untested. Gmail credentials were not requested or exposed. Optional server-side history triggers require a DBA; application append-only guards are implemented and tested.

Admin → Email Outbox includes a read-only **Check Brevo** action for deployed key-format, account authentication, public recipient policy and configured sender-active checks. It does not send or retry email. See [Render deployment guide](docs/RENDER_FREE_DEPLOYMENT.md) for private API-key replacement.

## Student management module (prepared, not deployed)

Admin → Students provides server-side search/filter/sort/pagination, real counts,
profile and enrollment corrections, document/status controls, admission/audit
history, restricted CSV export and explicit legacy reconciliation. Student →
Profile supports owned contact updates and completion progress. Faculty → Student
Directory follows assigned subject programme/semester scope and omits personal
contact data. Registered email and enrollment identifiers remain protected.

Migration 0016 extends the existing students table and adds student_history. It
preserves names/identifiers/credentials and requires no new Render variables.
See [API, lifecycle, test and release notes](docs/STUDENT_MANAGEMENT.md).

Optional browser tests use `requirements-browser.txt` and
`python -m scripts.verify_student_browser`; they run against temporary SQLite and
save only synthetic verification screenshots. Production-image checks use
`python -m scripts.verify_render_image --image nexora-student-test` with disposable
TLS-required MySQL containers, never local MySQL or Aiven production.
