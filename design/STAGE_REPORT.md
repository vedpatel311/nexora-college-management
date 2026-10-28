# Reference-led implementation stage report

## 1. Audit / shared design
References: all three current images, mapped in `VISUAL_SPECIFICATION.md`. The composite filename is `nexora-ui-design.png.png`. Original logo identities and personal details from the university references are not reused.
Files: `design/VISUAL_SPECIFICATION.md`, `frontend/css/erp.css`, `frontend/css/assistant.css`, compatibility `frontend/css/style.css`.
Implemented: flat ERP tokens; navy full-width header; compact SVG icons; blue table column headers; small-radius panels, borders, dense controls; responsive table scrolling.
Visual comparison: not completed; browser capture unavailable. CSS dimensions are reference-derived targets, not verified pixel matches.

## 2. Student dashboard and pages
Primary reference: `portal-reference-2.png`; composite panel 6 informs expanded navigation.
Files: `frontend/student.html`, `frontend/js/student.js`, `app/academics.py`, `app/models.py`, `app/main.py`, migrations `0004`, `0006`.
Dashboard: exact order, two desktop columns: Time Table / Lecture Gross Attendance, Fees Details / University Result. Full-width header with original Nexora identity, working profile/notices/timetable shortcuts, collapsible navigation, account/logout. Separate Profile, Subjects, Timetable, Attendance, Fees, Exams, Results, Notices and Downloads routes.
APIs: `/api/student/overview`, `/api/student/profile`, `/api/student/{section}`, protected `/api/student/results/{id}/pdf` and `/api/student/hall-tickets/{id}/pdf`. Ownership comes from the session; request IDs cannot select another student. Unpublished results/exams remain hidden. Attendance percentages count only recorded attendance. Fee payment is visible only after admin confirmation. Hall tickets require admin authorization for that student and published exam.
MySQL: admission → approval → enrollment → timetable → attendance entry/read → marks save/submit/publish/read/PDF → fee issue/verify/read → targeted notices → published exam → hall-ticket authorization/PDF verified with labelled synthetic data.
Remaining differences: result columns show published assessment scores/outcomes, rather than unconfigured semester credits/SGPA; no fabricated attendance/fees/grades are inserted to fill empty panels. No borrowed university photos, identity icons or blurred overlays. View All links follow the composite. Visual/browser interaction verification is outstanding.

## 3. Faculty / admin portals
References: composite panels 7 and 8.
Files: `frontend/staff.html`, `frontend/js/staff.js`, `frontend/css/erp.css`, `frontend/portal.html`, `frontend/js/portal.js`, `app/academics.py`, `app/main.py`.
Faculty: assigned subjects, timetable, roster selection, attendance radio entry, assessment draft entry, submission status, notices. Backend assignment + lecture-owner + roster checks; future attendance denied; recorded attendance cannot be silently overwritten. Draft marks may be edited; submitted/published marks are locked.
Admin: admissions table and approval/rejection/enrollment forms, student listing, faculty creation/listing, programmes/semester counts, subjects/assignments, timetable creation, attendance oversight, exam creation/publication at creation, explicit hall-ticket authorization, assessment maxima/pass-mark configuration, submitted mark review/publication, fee issue/confirmation, notices, enquiry inbox, public course/contact configuration.
APIs: original dashboard/admissions APIs preserved; new `/api/faculty/*` reads/writes; `/api/admin/records/{section}`, `/api/admin/programmes`, `/subjects`, `/faculty`, `/assignments`, `/lectures`, `/assessments`, `/marks/{id}/publish`, `/fees`, `/fees/{id}/verify`, `/exams`, `/hall-tickets`, `/notices`, `/courses/{id}`, `/site-contact`.
Verified: backend permission/validation tests plus live MySQL academic workflow. Browser forms have not been exercised in a browser. Columns on management pages expose record IDs where richer joins can improve readability. Corrections/reopening, account editing, batch operations, full pagination, recurring timetable and room/class conflict coverage need further work. No claim of a finished administrative product.

## 4. Public pages and assistant
References: composite panels 1–5, 9–11; university login is secondary context only.
Files: `frontend/index.html`, `about.html`, `courses.html`, four course-detail documents, `contact.html`, `login.html`, `admissions.html`, `frontend/css/public.css`, `frontend/js/public.js`, `login.js`, `admissions.js`, `assistant.js`, `app/public.py`, `app/assistant.py`, migration `0005`.
Separate `/login` split view and `/admissions` compact form. Old `/#login` and `/#admissions` links redirect. Server login validates the optional selected role while old email/password clients remain compatible. Course names/descriptions/durations and admissions programme links load from MySQL. The four requested catalogue entries are persisted; unspecified durations remain unset. Existing MCA semester count is used where linked; other courses require valid administrative programme configuration before they accept applications. No guessed durations/fees/eligibility policies.
Contact uses configurable details and the persisted enquiry endpoint. Assistant uses a compact floating navy popup, suggestions/input and deterministic FAQ responses. Student academic answers call the same authorized read functions; no generated metrics, remote AI or client secrets.
Verified: 13 live page URLs and linked assets/routes; all four MySQL course entries; five public FAQ responses; academic FAQ ownership/CSRF; separate-page and role-validation tests. Illustrative campus SVG is explicitly labelled and not presented as a real facility. Browser screenshots and DOM interaction checks are outstanding.

## 5. Tests / missing functionality
28 backend tests pass; one dependency deprecation warning. Node syntax checks pass. MySQL migrations applied additively through `0006`. Live regression script and report are saved. Synthetic PDFs have been rendered and visually inspected; no browser captures exist.

Still required before full completion: browser screenshots + correction loop for EVERY page; institutional subject credits/assessment weighting/grade-point rules and semester SGPA/CGPA/consolidated marksheets; controlled corrections/review rejection/audit of edits; account updates/reset/delivery; supplementary/re-exam and promotion/history workflows; electives, full academic-year/cohort modeling, recurring scheduling, pagination and deployment hardening. Existing dates/scope are programme + semester; an academic-year/cohort dimension must be introduced before multi-intake production use. No production-readiness claim.
