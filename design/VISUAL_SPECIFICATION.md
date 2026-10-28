# Nexora reference audit and visual specification

Inspected every image currently in `design/references/` before implementation:
- `portal-reference-1.png` (2047 × 1129): university login. Context for a conventional ERP; do not reproduce its university logos, student identity, anniversary claims, captcha or social links.
- `portal-reference-2.png` (2047 × 1095): primary student dashboard source. Full-width navy header, collapsed navigation, four academic panels in an exact 2 × 2 grid.
- `nexora-ui-design.png.png` (1536 × 1024): approved composite. Panels 1–11 map to Homepage, About, Courses, Contact, Login, Student, Faculty, Admin, Admissions, Course Details and Assistant. No generated-name images remain in the current directory and no exact `nexora-ui-design.png` file exists.

Dimensions below are desktop implementation targets inferred from raster proportions, not claimed source CSS. Composite panels are reduced previews; use a 1366 × 900 public/portal baseline and the full 2047 × 1095 viewport for primary ERP comparison. The user explicitly requests navy public navigation despite the white homepage bar in composite panel 1.

## Shared tokens
Navy #19396b (ERP bar), #062b50 (public bar), medium table blue #1986c5, button blue #0065ba, white #fff, page grey #f1f2f5, borders #e1e5eb, body text #172b45. Arial/Helvetica/system sans (no external font dependency); public body 14–16px, ERP body 13–14px, table text 12–14px, section titles 19–22px, main public headings 28–36px. Flat white panels, 1px borders, 2–4px radius, faint shadow. SVG line/solid icons, no emoji. Focus rings 3px; errors/status announced. Tables retain blue column headers with white bold labels, thin grey cell borders, alternating white/very light grey rows, 9–12px cell padding. No welcome banner in portals.

## Page mapping and layout targets

| Page | Reference | Header / navigation | Content and component structure |
|---|---|---|---|
| Home | Composite 1 | 64–72px navy, Nexora logo left (28px), central 14px links, white Portal Login button right | Full-width campus hero ~430px; left headline 36px and two small actions; four equal academic highlights below (~115px); four-course preview and compact footer. Clearly labelled illustrative image. |
| About | Composite 2 | Same public header | Campus banner ~230px with left heading, short introduction; image left 42%, vision/mission right 58%, ~28px gap; no achievements or fabricated facts. |
| Courses | Composite 3 | Same public header | Centered title/subtitle; max-width 940px; four white panels in 2 × 2, ~24px gap, icon left, code/title/duration/actions right; configured database values only. |
| Contact | Composite 4 | Same public header | Centered heading; max-width 1000px; 45% contact-detail icon rows, 55% bordered message form; name/email/message; 38px input height, 4px radius; configured details only. |
| Login | Composite 5; university login secondary | Distinct full-height split, no sidebar | Navy branding/campus pane 44%; pale background form pane 56%; compact white form max 390px; role/email/password, 40px controls; authenticate on backend, never infer role from selection alone. |
| Admissions | Composite 9 | Public header | Separate page; centered heading; compact single form max 620px; name/email/phone/course then full-width blue Submit; inline confirmation/errors. |
| Course details | Composite 10 | Public header | Title band, max-width 1050px; 42% image, 58% duration/programme/overview rows and Apply action; no invented eligibility/fees. |
| Student dashboard | Primary ERP screenshot; composite 6 | Full-width 64–70px navy header; hamburger 48–58px left; original Nexora logo ~220px; dashboard title left, account/logout right. Collapsed navigation by default, expandable 190px white drawer matching composite. | 10–14px outer gutter; two equal columns, 10–16px gap; top-left Time Table, top-right Lecture Gross Attendance, bottom-left Fees Details, bottom-right University Result. White panels, grey 54px title strips, 20–24px table inset. At 2047px width titles 25px and headers 16px, at 1366px titles 20px and headers 13px. No KPI tiles. All cells query authorized DB records. |
| Student detail pages | Composite 6 sidebar / primary ERP components | Same header/drawer; Profile, Subjects, Attendance, Timetable, Fees, Exams, Results, Notices, Downloads | Single compact full-width panel/table with breadcrumb/current title; no invented records; error vs genuine empty state distinguished. |
| Faculty | Composite 7 | Navy 64px header + 190px white sidebar, role-specific links | Two-column subjects / today's lectures, attendance / assessment submission tables. Compact assignment-scoped data-entry forms below/on detail pages. |
| Admin | Composite 8 | Navy 64px header + 190px white sidebar | Compact counts band allowed only for admin, admissions + notices tables; detail pages use dense tables, filters/forms, visible review states. Preserve approval/enrollment. |
| Assistant | Composite 11 | Fixed lower-right 46px launch button; popup ~320 × 400px | Navy 42px header with minimize/close; white conversation, outlined quick questions, compact input/send footer; keyboard access, live-region responses; authenticated answers use own read-only records. |

## Responsive rules
At desktop the student 2 × 2 arrangement is mandatory. Collapse to a single column below 900px; preserve reading order timetable → attendance → fees → results. Scroll tables inside panels rather than overflow the page. At <=600px use a 56px header, 20px wordmark, hide secondary account text but retain labelled logout. Drawer overlays content, closes on Escape and links. Public mobile navigation is disclosure-based; two-column content stacks below 760px; all inputs retain labels and >=40px targets.

## Audit of existing code before this revision
Working: session authentication, role dashboards, programme/subject assignments, applications/review/enrollment, enquiry persistence. Public pages use static course text; login and admissions are incorrectly combined on home. Portal uses a welcome banner, KPI tiles, emoji and one subjects table; no timetable/attendance/fees/results tables or underlying academic models. Exams, downloads, results publication and academic write workflows are absent. Existing tests cover 17 backend checks; browser verification was previously blocked. No database reset is authorized or needed.
