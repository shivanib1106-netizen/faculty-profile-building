# UGC Academic/Research Score Calculation Methodology

This document describes the scoring engine implemented in
`backend/app/services/ugc_calculator.py` and the verified rule catalogue in
`backend/app/services/ugc_rules.py`. It is the authoritative explanation of how
activity records become a UGC 2018 Academic/Research Score in this application.

The engine is deliberately transparent: every awarded point is linked to a rule
code, a source reference, the activity status and the evidence status. The React
client never recalculates or adjusts a score; it renders the backend result.

---

## 1. What is being calculated

The application calculates the **Academic/Research Score under the UGC
Regulations, 2018, Appendix II, Table 2** ("Methodology for University and
College Teachers for calculating Academic/Research Score", Gazette of India,
18 July 2018).

Framework identifiers:

| Field | Value |
| --- | --- |
| Framework ID | `ugc-2018-ars` |
| Framework name | UGC 2018 Academic/Research Score |
| Rule version | `UGC-2018-ARS-v1.0` (stored on every rule and calculation) |
| Source table | Appendix II, Table 2 |
| Effective from | 2018-07-18 |
| Primary source | <https://www.ugc.gov.in/pdfnews/4033931_UGC-Regulation_min_Qualification_Jul2018.pdf> |

### Not the legacy API/PBAS score

The older 2010 API/PBAS system used three weighted categories (teaching,
research, administration) with different caps. It is **not** the same as the
2018 Academic/Research Score. This project does not mix the two. The bundled
framework is identified as `ugc-2018-ars` in API responses so it cannot be
confused with a legacy institutional PBAS calculation.

The Table 3A/3B shortlisting score used for direct recruitment of Assistant
Professors is also out of scope. Only Table 2 is implemented.

### Amendment review

The following amendments were reviewed:

| Amendment | Date | Effect used here |
| --- | --- | --- |
| UGC 2nd Amendment 2023 | 30-06-2023 | Qualification/eligibility provisions; no change to Table 2 point values |
| UGC 3rd Amendment 2023 | 31-07-2023 | Qualification/eligibility provisions; no change to Table 2 point values |
| UGC 4th Amendment 2024 | 07-06-2024 | Qualification/eligibility provisions; no change to Table 2 point values |

Source links recorded in the framework metadata:

- <https://www.ugc.gov.in/regulations>
- <https://www.ugc.gov.in/pdfnews/5751331_UGC-Regulations-Minimum-Qualifications-2023.pdf>
- <https://www.ugc.gov.in/pdfnews/4299042_Appointment-of-Teachers-and-other-Academic-Staff-amendment-of-UGC-Regulations-2023.pdf>
- <https://www.ugc.gov.in/pdfnews/6079221_4th-Amendment-Minimum-Qualifications-regulations.pdf>

No numeric value in the catalogue is invented. If a value cannot be verified
from the official table it is omitted or marked `pending_verification` rather
than guessed.

---

## 2. Scoring model

For each activity the engine performs these steps:

1. **Resolve the UGC rule.** The activity type and the optional classification
   fields select a rule code. An explicit `scoringItem` / `ruleCode` in the
   activity overrides inference.
2. **Determine the base value and unit.** Fixed-value items ignore
   `durationOrUnits`; per-item rules multiply the base by the unit count.
3. **Apply the official share.** Author, project-role and supervision shares are
   applied to publication, project and guidance rules.
4. **Apply impact-factor augmentation** to research papers only.
5. **Gate by workflow and evidence.** Rejected items never score. An official
   calculation only accepts HOD-approved activities; verified evidence is
   required by default.
6. **Apply the combined 30% cap** to categories 5(b) and 6.
7. **Apply optional institutional category caps** when configured.
8. **Compute totals, category totals, eligibility checks and warnings.**

Every activity appears in `activities_breakdown` even when it scores zero, with
the reason recorded in `warnings`. This is intentional: an activity that is not
a Table 2 item is retained in the faculty profile but never silently disappears.

---

## 3. Verified Table 2 rule catalogue

The catalogue contains 37 rules. `UGC2018-1-RP` uses 8 points for
Sciences/Engineering/Agriculture/Medical/Veterinary and 10 points for
Languages/Humanities/Arts/Social Sciences/Library/Education/Physical Education/
Commerce/Management.

### Item 1 — Research papers

| Rule code | Item | Points | Unit |
| --- | --- | --- | --- |
| `UGC2018-1-RP` | Peer-reviewed or UGC-listed journal paper | 8 (science) / 10 (humanities) | per paper |

Impact-factor augmentation replaces the base paper value using the official
augmentation table:

| Impact factor | Augmented paper score |
| --- | --- |
| ≥ 10 | 30 |
| ≥ 5 and < 10 | 25 |
| ≥ 2 and < 5 | 20 |
| ≥ 1 and < 2 | 15 |
| ≥ 0 and < 1 | 10 |

The official wording is that the paper "would be augmented as follows"; the
application therefore uses the augmented value as the paper score rather than
adding it to the base. A paper without a supplied impact factor uses the base
value (8 or 10) and emits a warning.

### Item 2 — Publications other than research papers

| Rule code | Item | Points | Unit |
| --- | --- | --- | --- |
| `UGC2018-2A-BOOK-INT` | Authored book, international publisher | 12 | per book |
| `UGC2018-2A-BOOK-NAT` | Authored book, national publisher | 10 | per book |
| `UGC2018-2A-CHAPTER` | Chapter in an edited book | 5 | per chapter |
| `UGC2018-2A-EDITOR-INT` | Editor, international publisher | 10 | per book |
| `UGC2018-2A-EDITOR-NAT` | Editor, national publisher | 8 | per book |
| `UGC2018-2B-TRANS-BOOK` | Translated book | 8 | per book |
| `UGC2018-2B-TRANS-CHAPTER` | Translated chapter or paper | 3 | per unit |

### Item 3 — ICT-mediated teaching-learning, content and curricula

| Rule code | Item | Points | Unit |
| --- | --- | --- | --- |
| `UGC2018-3A-PEDAGOGY` | Development of innovative pedagogy | 5 | per activity |
| `UGC2018-3B-CURRICULUM` | Design of new curricula/courses | 2 | per course |
| `UGC2018-3C-MOOC-COMPLETE` | Complete 4-credit MOOC in four quadrants | 20 | per course |
| `UGC2018-3C-MOOC-MODULE` | MOOC module/lecture in four quadrants | 5 | per module |
| `UGC2018-3C-MOOC-SME` | MOOC content writer/subject matter expert | 2 | per module |
| `UGC2018-3C-MOOC-COORD` | MOOC course coordinator (4 credits) | 8 | per course |
| `UGC2018-3D-ECONTENT-COURSE` | e-content for a complete course/e-book | 12 | per course |
| `UGC2018-3D-ECONTENT-MODULE` | e-content module | 5 | per module |
| `UGC2018-3D-ECONTENT-CONTRIB` | Contribution to an e-content module | 2 | per module |
| `UGC2018-3D-ECONTENT-EDITOR` | Editor of e-content | 10 | per course |

For a MOOC of fewer than four credits, the engine applies 5 marks per credit
(complete MOOC) or 2 marks per credit (course coordinator), capped at the
four-credit value.

### Item 4 — Research guidance, projects and consultancy

| Rule code | Item | Points | Unit |
| --- | --- | --- | --- |
| `UGC2018-4A-PHD-AWARDED` | Ph.D. degree awarded | 10 | per degree |
| `UGC2018-4A-PHD-SUBMITTED` | Ph.D. thesis submitted | 5 | per thesis |
| `UGC2018-4A-MPHIL` | M.Phil./P.G. dissertation awarded | 2 | per degree |
| `UGC2018-4B-PROJECT-COMP-HIGH` | Completed project, grant > ₹10 lakh | 10 | per project |
| `UGC2018-4B-PROJECT-COMP-LOW` | Completed project, grant < ₹10 lakh | 5 | per project |
| `UGC2018-4C-PROJECT-ONGOING-HIGH` | Ongoing project, grant > ₹10 lakh | 5 | per project |
| `UGC2018-4C-PROJECT-ONGOING-LOW` | Ongoing project, grant < ₹10 lakh | 2 | per project |
| `UGC2018-4D-CONSULTANCY` | Consultancy project | 3 | per project |

Exactly ₹10 lakh is treated as the "less than" row because the official table
specifies "more than" and "less than". A missing project amount uses the
lower-value row and emits a warning.

### Item 5 — Patents, policy documents and awards

| Rule code | Item | Points | Unit |
| --- | --- | --- | --- |
| `UGC2018-5A-PATENT-INT` | International patent (granted) | 10 | per patent |
| `UGC2018-5A-PATENT-NAT` | National patent (granted) | 7 | per patent |
| `UGC2018-5B-POLICY-INT` | Policy document to an international body | 10 | per document |
| `UGC2018-5B-POLICY-NAT` | Policy document to the Central Government | 7 | per document |
| `UGC2018-5B-POLICY-STATE` | Policy document to a State Government | 4 | per document |
| `UGC2018-5C-AWARD-INT` | International award or fellowship | 7 | per award |
| `UGC2018-5C-AWARD-NAT` | National award or fellowship | 5 | per award |

The UGC table refers to granted patents. The application records the patent
scope explicitly; the evidence document should be the grant/publication extract.

### Item 6 — Invited lectures, resource persons and presentations

| Rule code | Item | Points | Unit |
| --- | --- | --- | --- |
| `UGC2018-6-INVITED-ABROAD` | International event abroad | 7 | per item |
| `UGC2018-6-INVITED-WITHIN` | International event within the country | 5 | per item |
| `UGC2018-6-INVITED-NATIONAL` | National event | 3 | per item |
| `UGC2018-6-INVITED-STATE` | State/university event | 2 | per item |

Mere attendance or participation in a seminar/workshop is not a Table 2 scoring
item. It is retained in the profile with zero points and a warning. An invited
lecture, resource-person role, paper presentation or full paper in proceedings
can be scored under item 6.

---

## 4. Author, project and supervision shares

| Situation | Share |
| --- | --- |
| Sole/single author, or one author supplied | 100% |
| Two authors | 70% each |
| More than two authors: first/principal/corresponding | 70% |
| More than two authors: other joint author | 30% |
| Project Principal Investigator | 100% |
| Project Co-Principal Investigator / joint PI | 50% |
| Ph.D. supervision, supervisor only | 100% |
| Joint supervision (supervisor and co-supervisor) | 70% each |

If the author count or role is missing, the engine applies a documented default
(70% first-author share for papers, full PI share for projects) and records a
warning so the assumption can be corrected before the official calculation.

---

## 5. Caps and minimum-category rule

### Combined 30% cap

The combined score from item **5(b) Policy Document** and item **6 Invited
lectures/Resource Person/Paper presentation** is capped at 30% of the total
research score, as required by the Table 2 notes.

Let `other` be the score from all other items and `capGroup` the score from
5(b) and 6. The engine solves:

```
total = other + min(capGroup, 0.30 × total)
```

When the cap is triggered, each 5(b)/6 activity is reduced proportionally and a
warning is added to the activity and to the calculation. If no other category
contributes, there is no meaningful total base for the cap; the scores remain
visible and the engine records that the cap was not triggered.

### Minimum three of six categories

The Table 2 notes require the research score to be drawn from a minimum of three
of the six categories. The engine reports `categoriesWithScore` and adds a
warning when fewer than three categories contribute. It does not fabricate
missing categories.

### Institutional category caps

UGC Table 2 does not prescribe a score cap per category. The application
supports an optional institutional cap through
`activity_categories.max_score_limit`. It is `null` by default, meaning no
institutional cap. When an administrator sets a limit, the category and its
activities are scaled proportionally and the cap is reported in
`cap_applied`.

---

## 6. Official versus provisional calculations

| Calculation type | Stored status | Activities included |
| --- | --- | --- |
| `VERIFIED_ONLY` | `OFFICIAL` | HOD-approved only; verified evidence required by default |
| `ALL_ACTIVITIES` | `PROVISIONAL` | Draft, Pending, Approved (and Rejected with zero points) for preview |

Evidence gating is controlled by `REQUIRE_VERIFIED_EVIDENCE` (default `true`).
When enabled, an approved activity whose linked document is missing, pending or
rejected is excluded from an official score and listed in
`missing_information`.

Recomputing an official score marks the previous official record `SUPERSEDED`
and writes a new calculation document. Provisional calculations are retained in
history but never replace the official record.

---

## 7. Eligibility profiles

The framework stores the eligibility profiles used for advisory checks:

| Profile ID | Cadre | Research score | Publications | Categories | Status |
| --- | --- | ---: | ---: | ---: | --- |
| `direct-associate-professor` | Associate Professor | 75 | 7 | 3 | verified |
| `direct-professor` | Professor | 120 | 10 | 3 | verified |
| `cas-professor` | Professor (CAS) | 110 | 10 | 3 | verified |
| `college-principal` | Principal | 110 | 10 | 3 | verified |
| `cas-associate-professor` | Associate Professor (CAS) | — | — | 3 | advisory |
| `institutional-review` | Any | — | — | 3 | advisory |

The default profile is `institutional-review`. For
`cas-associate-professor`, the regulation does not prescribe a numeric research
score threshold for that clause; the application therefore returns an advisory
status rather than inventing one. Institutional criteria still govern.

Administrators select the institution's active advisory profile in system
settings (`activeProfileId`, stored as `system_settings.active_profile_id`).
Every calculation uses that profile unless an administrator supplies a
`profileId` override in the calculation request. Faculty and HODs cannot choose
a profile; the selected profile is reported as `profileId` on the score object.
The settings payload exposes the available choices and their verification
status so an unverified or advisory profile is visible rather than presented as
a regulation threshold.

Eligibility is advisory. It does not block a faculty member from saving or
submitting activities.

---

## 8. Evidence, verification and documents

- Supported evidence formats: PDF, JPG, JPEG and PNG. The server checks the file
  extension, magic bytes, size and non-empty content; it does not trust the
  browser-provided MIME type.
- Files are stored outside the web root under `UPLOAD_FOLDER/<faculty_id>/` with
  a random stored name and a SHA-256 checksum recorded in MongoDB.
- Document metadata is stored in the `documents` collection with
  `verification_status` `Pending`, `Verified` or `Rejected`.
- Downloads are authenticated: owners, the department HOD and administrators.
- An activity can link to a document with `documentId`; the upload route also
  links a document to an activity with the optional `activityId` upload field.
- HOD approval and document verification are separate states. An official score
  requires HOD approval and, by default, verified evidence.
- HODs verify evidence through `GET /api/hod/documents` and
  `PUT /api/hod/documents/{id}/verify`, which are limited to their own
  department. Administrators use the equivalent `/api/admin/documents` routes
  across all departments. Rejection requires remarks, and both paths notify the
  owner and write an audit log entry.

---

## 9. API surface

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/scores/calculate` | Calculate and persist a score |
| `GET` | `/api/scores` | Latest official score or provisional preview |
| `GET` | `/api/scores/category/{key}` | One category (`cat1`, `cat2`, `cat3`) |
| `GET` | `/api/scores/history` | Calculation history |
| `GET` | `/api/scores/history/{id}` | Full persisted breakdown |
| `GET` | `/api/admin/scoring-rules` | Verified rule catalogue |
| `PUT` | `/api/admin/scoring-rules/{id}` | Institutional per-activity cap/version overrides |
| `GET` | `/api/hod/documents` | Department evidence queue |
| `PUT` | `/api/hod/documents/{id}/verify` | Verify/reject department evidence |
| `GET` | `/api/admin/documents` | Institution-wide evidence queue |
| `PUT` | `/api/admin/documents/{id}/verify` | Verify/reject any evidence |
| `GET` | `/api/reports/preview` | Faculty report preview |
| `GET` | `/api/reports/download` | Faculty PDF report |
| `GET` | `/api/hod/reports`, `/api/hod/reports/download` | Department report |
| `GET` | `/api/admin/reports/preview`, `/api/admin/reports/download` | Institution report |

Calculation request:

```json
{
  "calculationType": "VERIFIED_ONLY",
  "academicYear": "2026-2027",
  "facultyId": "optional for HOD/admin",
  "profileId": "optional admin-only eligibility profile override"
}
```

`facultyId` is role-scoped: an HOD may only target faculty in their department.
`profileId` is accepted from administrators only and overrides the institution's
active advisory profile for that calculation.

Every calculation response includes `frameworkId`, `ruleVersion`,
`profileId`, totals, category breakdowns, eligibility, warnings and
`missingInformation`. PDF reports are generated server-side with ReportLab and
contain the same traceable values.

---

## 10. MongoDB collections

| Collection | Purpose |
| --- | --- |
| `users` | Accounts, roles, password hashes, active status |
| `faculty_profiles` | Personal and departmental profile data |
| `qualifications`, `teaching_experience` | Profile CRUD records |
| `activities` | Category I/II/III activity documents + `additional_data` |
| `documents` | Evidence metadata, checksum, verification state |
| `activity_categories` | Category keys/activity types + optional caps |
| `academic_years` | Academic-year labels and active year |
| `frameworks`, `scoring_rules` | Versioned UGC framework and catalogue |
| `api_calculations` | Official/provisional calculation history |
| `audit_logs` | Actor/action trail |
| `notifications` | In-app notifications |
| `token_blocklist` | Revoked JWT identifiers |
| `password_reset_tokens` | Hashed reset tokens |

Indexes are created at application startup in `app/db.py`.

---

## 11. Transparency and limitations

- The engine never invents a UGC value. A missing classification uses a
  documented default with a warning, or the activity scores zero with an
  explanation.
- A rule with `verification_status` other than `verified` is not silently
  applied; the calculation reports it.
- Impact factor must come from the official Thomson Reuters/Clarivate list; the
  application stores what the faculty member supplies and applies the official
  augmentation tier. It does not query Clarivate.
- Administrative caps and rule-version overrides are institutional choices and
  are labelled as such; they are not presented as UGC requirements.
- The score is an aid for CAS/recruitment review, not a substitute for the
  screening/selection committee's decision.
