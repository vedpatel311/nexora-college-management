# Nexora College Management System — Codex Project Instructions

## Mission
Build **Nexora CMS** from scratch into a complete, genuinely working, easy-to-use college management system. The current repository is a **Phase 1 runnable foundation**, not a complete product. Extend the existing code incrementally; do not replace it wholesale without clear justification. Prioritize correct end-to-end workflows over decorative mockups.

## Locked technology choices
- Frontend: semantic **HTML5, CSS3, vanilla JavaScript** (no React/Vue or mandatory frontend build tooling).
- Backend: **Python FastAPI**, Pydantic, SQLAlchemy ORM.
- Database: **MySQL 8.x**, using PyMySQL as currently configured.
- Authentication: database-backed sessions in **HttpOnly cookies**, hashed passwords (current project uses Argon2 via pwdlib), server-enforced role permissions, CSRF protection for authenticated writes.
- Same-origin frontend and API served by FastAPI; REST endpoints under `/api/`.
- PDF generation later: ReportLab for hall tickets, marksheets and receipts where appropriate.
- Tests: pytest for backend and permission rules; browser/end-to-end tests when feasible.
- Avoid needless complexity: no microservices, Kubernetes, GraphQL, Redux, or unnecessary frameworks.

## Roles
1. **Admin**: admission review/approval, account creation, academic configuration, faculty assignments, exams, result review/publication, fee verification, notices, academic promotion, and authorized re-exam workflows.
2. **Faculty**: assigned courses/rosters, attendance entry, timetable, CCE/internal marks entry, marks submission, and authorized supplementary marks entry.
3. **Student**: own profile, subjects, timetable, attendance, fees, notices, hall tickets, published results/marksheets, academic history, and elective choices when enabled.

**Never rely on hiding UI buttons for authorization.** Every protected endpoint must enforce role and, where relevant, record ownership, subject assignment, programme/semester scope, and publication status.

## Product scope and required workflows
- **Public website**: polished homepage, programmes, admissions information, enquiry and application forms. These pages may use a different design from the internal portal.
- **Admissions**: prospective student applies -> admin reviews/verifies -> approves or rejects -> approved application can be enrolled and linked to a student account. Track statuses and avoid duplicate enrollment.
- **Academic administration**: programmes, semesters, subjects, electives, student records, faculty records, faculty-to-subject assignments and class rosters.
- **Timetable**: admin/faculty schedule management; student and faculty see only relevant schedules.
- **Attendance**: faculty marks attendance only for assigned classes/subjects and permitted dates; student sees own per-subject totals and percentages.
- **Assessment**: configurable internal/CCE components (including theory/practical where relevant); faculty enters/submits marks, admin reviews and publishes; students see only published results.
- **Exams**: exam schedules, hall tickets and PDF downloads; results/marksheets with SGPA/CGPA computed from explicit institutional grading rules. Do not invent grading rules: make them configurable or obtain requirements.
- **Supplementary/re-exam**: admin authorizes eligible failed-subject attempts; assigned faculty enters marks; admin reviews/publishes revised results; preserve original attempt and full history.
- **Promotion**: eligibility-based semester progression, with auditable decisions and preserved academic history; handle elective selections.
- **Fees**: fee schedules, dues and payment status, admin verification. **Opening a UPI QR or payment link is not proof of payment.** Do not mark fees paid without verified transaction evidence or authorized admin confirmation.
- **Notices**: admin publishes targeted announcements; student/faculty views reflect audience.
- **Optional later enhancement**: Gemini-powered assistant. Never expose keys in client code; personalize data only after ownership/permission checks. AI is not a prerequisite for core CMS.

## Design direction
- Clean, simple, professional, responsive UI: navy/blue, white and light grey, accessible contrast, straightforward navigation and readable tables/forms.
- Internal student/faculty dashboards are **inspired** by screenshots of a real CHARUSAT university ERP portal provided in the original planning chat, not exact copies. Important dashboard areas: **Timetable**, **Lecture Gross Attendance**, **Fees Details**, and **University Result**. Use real database data or explicit empty states, not invented metrics.
- Admin dashboard should surface useful counts, pending admissions, assignments, publication tasks and notices.
- Public homepage and admissions/application pages may have a more distinct, attractive design.
- Responsive mobile layouts, consistent navigation, loading/empty/error states and form validation.

## Current Phase 1 repository (inspect before modifying)
- `app/main.py`: FastAPI app, static routes, login/logout/session logic, role-specific dashboard endpoints.
- `app/database.py`: MySQL engine and SQLAlchemy base.
- `app/models.py`: users, sessions, programmes, subjects, students and faculty assignments.
- `app/seed.py`: opt-in fake demo data.
- `frontend/index.html`: public homepage/login.
- `frontend/portal.html`: shared portal view.
- `frontend/css/style.css`, `frontend/js/login.js`, `frontend/js/portal.js`: UI assets.
- `requirements.txt`, `.env.example`, `mysql_setup.sql`, `README.md`.
- `tests/` exists but may not yet contain meaningful tests.

Existing endpoints include `/api/health`, `/api/auth/login`, `/api/auth/me`, `/api/auth/logout`, `/api/dashboard/admin`, `/api/dashboard/faculty`, and `/api/dashboard/student`. Review actual code before assuming behavior.

## Local development context
- User develops on **macOS Apple Silicon**, zsh, VS Code, Python virtual environment `.venv`.
- MySQL client reported version **8.4.10**; user reported MySQL is running and completed database-user password setup.
- Intended local database name: `nexora_cms`; intended app MySQL user: `nexora` at `localhost`.
- A weak temporary password was mentioned in chat. **Never put passwords in AGENTS.md, committed source, screenshots, or logs.** Ask the user to confirm their private `.env` works; recommend changing weak credentials. `.env` must stay ignored by git.
- User initially typed `.ven` instead of `.venv`; verify the active environment rather than assuming it.
- Homebrew install previously failed due to DNS resolution, but the user subsequently reported MySQL running. Do not reinstall MySQL unless diagnostics prove necessary.
- Initial project was delivered as `Nexora_CMS_Phase1.zip` and extracted to `nexora_phase1`.

## Working practices
1. **First inspect the repository** and README, confirm exact dependencies/configuration, and report what is implemented versus missing.
2. **Get Phase 1 running first**: Python dependencies, `.env` (without printing secrets), MySQL connection, schema initialization/seed, start Uvicorn, check health/login/dashboard endpoints.
3. Use small, verifiable increments. Implement **full vertical slices** (models + migration + API + permissions + UI + tests), not disconnected screens.
4. Introduce **Alembic migrations before evolving the database schema**; don't use `create_all` as the long-term migration mechanism.
5. Keep changes compatible with existing data; avoid destructive resets and never drop tables without explicit user approval.
6. Write secure SQLAlchemy queries; validate input; enforce unique constraints, transactional workflows, audit trails and safe file/PDF access.
7. Test both authorized and forbidden cross-role/cross-student access. Use only fake seed identities and data.
8. Explain commands for **macOS zsh**. When troubleshooting, ask for exact error output and avoid requesting passwords or `.env` contents.
9. Do not claim a feature works without actually running relevant tests or explaining what could not be verified.
10. Maintain/update README and an implementation checklist as the project progresses.

## Implementation order
**Phase 1 — Stabilize foundation**: local MySQL + FastAPI startup, demo seed, three logins, session persistence, dashboard UI, basic tests, environment hygiene.
**Phase 2 — Admissions and admin core**: public application/enquiry; admin review; student/faculty management; programmes/semesters/subjects/assignments.
**Phase 3 — Academic operations**: faculty roster, attendance, timetable; student timetable and attendance.
**Phase 4 — Assessments/results**: mark components, submission/review/publication, grading configuration, SGPA/CGPA, PDF marksheets.
**Phase 5 — Exams/re-exams**: exam schedules, hall tickets, supplementary authorization, attempt history.
**Phase 6 — Fees, notices, electives, promotion**: verified payment status, communication, academic progression/history.
**Phase 7 — Optional AI, polish, security, E2E testing and deployment readiness**.

## Immediate next task for Codex
Inspect the checked-out project, get Phase 1 running on this Mac with MySQL, and fix concrete errors. Then propose and implement the first tested Phase 2 vertical slice: **public admission application -> admin review -> approved student enrollment**, preserving the existing stack and style. Ask only for missing requirements that block correct implementation.

## Source of truth
This instruction file consolidates the user's planning conversation and three previously shared project documents (project report, handover/test cases, chronological-flow slides). Those documents describe desired behavior and some legacy choices; **the locked stack above overrides legacy PostgreSQL/other technology references**. If the documents are available in the workspace, review them for exact workflows and test cases. If not, do not pretend to have read them; rely on this specification and ask for them only if needed.
