# Nexora programme content audit

Existing MySQL records inspected before changes, 28 October 2026:

| Field | Existing state | Action |
|---|---|---|
| Names / levels | Four requested degrees, correctly classified | Retain |
| Introduction / overview | Original generic academic prose | Keep original, tighten prose where needed |
| Duration | Explicit labels unset; MCA has linked 4-semester programme | Preserve until explicit Nexora approval; do not relabel another university's duration as ours |
| Honours | No dedicated field | Add editable route + explicit publication control |
| Eligibility | Unset / unverified | Render confirmed text only; source criteria stay internal pending approval |
| Learning / career lists | Populated, generic and non-guaranteed | Show compact sections, describe as indicative areas/possible paths |
| Fee label | Unset, no separate approval or period | Add approval and explicit billing-period fields; never publish unapproved values |
| Intake | No public field | Do not add source capacities to Nexora |
| Curriculum | Unverified | Keep official semester allocations unpublished |
| Images / navigation / application links | Working | Preserve |

Source facts and qualifications are recorded only in `charusat-programmes-2026-10-28.json`. That file is outside the frontend/static tree and is not included in public API responses. It is a research snapshot, not an import of admission policy or prices.

Original Nexora programme descriptions, generic academic areas and possible careers are authorized by the user's content request. Adopting another institution's entry criteria or optional degree route requires explicit confirmation. Research alone is not approval. Fee approval is independent and always requires an explicit Nexora label, billing period and administrator confirmation.


## Approval and implementation
The user explicitly chose **Approve durations, Honours and eligibility** on 28 October 2026. Migration 0010 records that approval and publishes only those adopted Nexora policies. Migration 0009 adds independent fee-period/approval controls and an approved Honours route field. Existing academic semesters, applications, users, fees and images are preserved. Original generic descriptions/learning/career prose remains editable in MySQL. No source fee or intake value was imported into public records.

Public pages retain the existing image/overview/facts/Apply layout and add three compact information blocks for eligibility, indicative learning areas and possible careers. No official semester allocation or placement guarantee is presented.

Fee amounts and billing periods require independent Nexora approval. Unapproved values are excluded from both public HTML and the public courses API; approved fee changes record an administrator/time, and later edits withdraw publication unless explicitly reapproved. Public Honours text similarly requires confirmation.

Verification: 41 backend tests; JavaScript selection checks for all four courses; read-only live MySQL/HTTP checks saved in `design/verification/approved-course-content-report.json`. Browser screenshot verification remains unavailable under the previously reported macOS capture limitation.
