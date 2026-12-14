"""Verified UGC (2018) Academic/Research Score catalogue.

The values in this module are transcribed from the official UGC Regulations,
2018, Appendix II, Table 2 ("Methodology for University and College Teachers
for calculating Academic/Research Score"), Gazette of India, 18 July 2018.

No numeric value in this file is an invention.  Where the regulation does not
prescribe a value, the rule is omitted or marked ``pending_verification``.
The 2023 (2nd/3rd) and 2024 (4th) amendment notifications were reviewed: they
amend qualification/eligibility provisions and Table 3A/3B rows, but do not
change the Table 2 point values.  Those amendments are recorded in the
framework metadata below.
"""
from __future__ import annotations

from datetime import datetime, date
from decimal import Decimal, ROUND_HALF_UP

from app.db import get_db
from app.utils.helpers import now_utc

FRAMEWORK_ID = "ugc-2018-ars"
RULE_VERSION = "UGC-2018-ARS-v1.0"
REGULATION_NAME = (
    "UGC (Minimum Qualifications for Appointment of Teachers and other Academic "
    "Staff in Universities and Colleges and other Measures for the Maintenance "
    "of Standards in Higher Education) Regulations, 2018"
)
SOURCE_URL = "https://www.ugc.gov.in/pdfnews/4033931_UGC-Regulation_min_Qualification_Jul2018.pdf"
SOURCE_TABLE = "Appendix II, Table 2 (Gazette of India, 18 July 2018)"
EFFECTIVE_FROM = "2018-07-18"

TWO_PLACES = Decimal("0.01")


def q(value):
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _sci(value):
    return Decimal(str(value))


def _rule(
    code,
    group,
    sub_category,
    description,
    base,
    activity_types,
    *,
    category_code="CATEGORY_III",
    unit="fixed",
    requires_evidence=True,
    source=None,
    variant="",
):
    return {
        "rule_code": code,
        "framework_id": FRAMEWORK_ID,
        "category_code": category_code,
        "group": group,
        "group_label": _GROUP_LABELS.get(group, group),
        "sub_category": sub_category,
        "activity_type": activity_types[0] if activity_types else "Other",
        "activity_types": activity_types,
        "variant": variant,
        "description": description,
        "base_score": float(base),
        "base_score_science": float(base),
        "base_score_humanities": float(base),
        "scoring_unit": unit,
        "max_score_per_activity": None,
        "author_role_weights": {},
        "rule_version": RULE_VERSION,
        "framework_name": "UGC 2018 Academic/Research Score",
        "regulation_name": REGULATION_NAME,
        "regulation_year": 2018,
        "amendment_version": "Consolidated with 2nd/3rd Amendments 2023 and 4th Amendment 2024",
        "applicable_cadres": [
            "Assistant Professor",
            "Associate Professor",
            "Professor",
            "Professor & Head",
        ],
        "applicable_disciplines": ["science", "humanities"],
        "effective_from": EFFECTIVE_FROM,
        "effective_to": None,
        "source_reference": source or f"{SOURCE_TABLE}, S.No. {group}",
        "source_url": SOURCE_URL,
        "verification_status": "verified",
        "requires_evidence": requires_evidence,
        "is_active": True,
        "created_at": now_utc(),
        "updated_at": now_utc(),
    }


_GROUP_LABELS = {
    "1": "1. Research papers in peer-reviewed or UGC-listed journals",
    "2": "2. Publications other than research papers",
    "3": "3. ICT-mediated teaching-learning, content and curricula",
    "4": "4. Research guidance, projects and consultancy",
    "5": "5. Patents, policy documents and awards",
    "5b": "5(b). Policy documents",
    "5c": "5(c). Awards and fellowships",
    "6": "6. Invited lectures, resource persons and conference presentations",
}


def rule_catalogue():
    """Return the complete verified UGC Table 2 rule set."""
    rules = []

    # 1. Research papers -----------------------------------------------------
    rules.append(
        _rule(
            "UGC2018-1-RP",
            "1",
            "Research paper in peer-reviewed or UGC-listed journal",
            "08 points per paper for Sciences/Engineering/Agriculture/Medical/"
            "Veterinary; 10 points per paper for Languages/Humanities/Arts/Social "
            "Sciences/Library/Education/Physical Education/Commerce/Management "
            "and related disciplines.",
            _sci("8"),
            ["Research Publications"],
            unit="per_paper",
            source=f"{SOURCE_TABLE}, S.No. 1",
            variant="SCIENCE_8 / HUMANITIES_10",
        )
    )

    # 2. Publications --------------------------------------------------------
    book_types = ["Books and Book Chapters"]
    rules.extend(
        [
            _rule(
                "UGC2018-2A-BOOK-INT",
                "2",
                "Authored book - international publisher",
                "12 points per book published by an international publisher.",
                _sci("12"),
                book_types,
                unit="per_book",
                variant="International publisher",
            ),
            _rule(
                "UGC2018-2A-BOOK-NAT",
                "2",
                "Authored book - national publisher",
                "10 points per book published by a national publisher.",
                _sci("10"),
                book_types,
                unit="per_book",
                variant="National publisher",
            ),
            _rule(
                "UGC2018-2A-CHAPTER",
                "2",
                "Chapter in edited book",
                "05 points per chapter in an edited book.",
                _sci("5"),
                book_types,
                unit="per_chapter",
                variant="Chapter in edited book",
            ),
            _rule(
                "UGC2018-2A-EDITOR-INT",
                "2",
                "Editor of book - international publisher",
                "10 points per edited book published by an international publisher.",
                _sci("10"),
                book_types,
                unit="per_book",
                variant="Editor - International publisher",
            ),
            _rule(
                "UGC2018-2A-EDITOR-NAT",
                "2",
                "Editor of book - national publisher",
                "08 points per edited book published by a national publisher.",
                _sci("8"),
                book_types,
                unit="per_book",
                variant="Editor - National publisher",
            ),
            _rule(
                "UGC2018-2B-TRANS-CHAPTER",
                "2",
                "Translation - chapter or research paper",
                "03 points per translated chapter or research paper.",
                _sci("3"),
                book_types,
                unit="per_unit",
                variant="Translation - chapter/paper",
            ),
            _rule(
                "UGC2018-2B-TRANS-BOOK",
                "2",
                "Translation - book",
                "08 points per translated book.",
                _sci("8"),
                book_types,
                unit="per_book",
                variant="Translation - book",
            ),
        ]
    )

    # 3. ICT-mediated teaching-learning, content and curricula --------------
    teaching_types = [
        "Teaching Materials Preparation",
        "Innovative Teaching Methods",
        "Curriculum Development / BOS",
        "Other Approved Teaching Activities",
    ]
    rules.extend(
        [
            _rule(
                "UGC2018-3A-PEDAGOGY",
                "3",
                "Development of innovative pedagogy",
                "05 points for development of innovative pedagogy.",
                _sci("5"),
                teaching_types,
                category_code="CATEGORY_I",
                variant="Innovative pedagogy",
            ),
            _rule(
                "UGC2018-3B-CURRICULUM",
                "3",
                "Design of new curricula and courses",
                "02 points per new curricula/course designed.",
                _sci("2"),
                teaching_types,
                category_code="CATEGORY_I",
                unit="per_unit",
                variant="New curricula/course",
            ),
            _rule(
                "UGC2018-3C-MOOC-COMPLETE",
                "3",
                "Complete MOOC in four quadrants (4-credit course)",
                "20 points for a complete 4-credit MOOC in four quadrants; "
                "05 marks per credit for a MOOC of lesser credits.",
                _sci("20"),
                teaching_types,
                category_code="CATEGORY_I",
                unit="per_unit",
                variant="Complete MOOC (4 credits)",
            ),
            _rule(
                "UGC2018-3C-MOOC-MODULE",
                "3",
                "MOOC module/lecture in four quadrants",
                "05 points per MOOC module/lecture developed in four quadrants.",
                _sci("5"),
                teaching_types,
                category_code="CATEGORY_I",
                unit="per_unit",
                variant="MOOC module/lecture",
            ),
            _rule(
                "UGC2018-3C-MOOC-SME",
                "3",
                "Content writer / subject matter expert for a MOOC module",
                "02 points per MOOC module as content writer/subject matter expert "
                "(at least one quadrant).",
                _sci("2"),
                teaching_types,
                category_code="CATEGORY_I",
                unit="per_unit",
                variant="MOOC content writer/SME",
            ),
            _rule(
                "UGC2018-3C-MOOC-COORD",
                "3",
                "Course coordinator for a MOOC (4-credit course)",
                "08 points for coordinating a 4-credit MOOC; 02 marks per credit "
                "for a MOOC of lesser credits.",
                _sci("8"),
                teaching_types,
                category_code="CATEGORY_I",
                unit="per_unit",
                variant="MOOC course coordinator",
            ),
            _rule(
                "UGC2018-3D-ECONTENT-COURSE",
                "3",
                "Development of e-content for a complete course/e-book",
                "12 points for e-content developed in four quadrants for a complete "
                "course/e-book.",
                _sci("12"),
                teaching_types,
                category_code="CATEGORY_I",
                unit="per_unit",
                variant="Complete e-content course/e-book",
            ),
            _rule(
                "UGC2018-3D-ECONTENT-MODULE",
                "3",
                "e-content per module",
                "05 points per e-content module developed in four quadrants.",
                _sci("5"),
                teaching_types,
                category_code="CATEGORY_I",
                unit="per_unit",
                variant="e-content module",
            ),
            _rule(
                "UGC2018-3D-ECONTENT-CONTRIB",
                "3",
                "Contribution to an e-content module",
                "02 points for contributing to an e-content module (at least one "
                "quadrant) of a complete course/paper/e-book.",
                _sci("2"),
                teaching_types,
                category_code="CATEGORY_I",
                unit="per_unit",
                variant="e-content contribution",
            ),
            _rule(
                "UGC2018-3D-ECONTENT-EDITOR",
                "3",
                "Editor of e-content for a complete course/e-book",
                "10 points for editing e-content for a complete course/paper/e-book.",
                _sci("10"),
                teaching_types,
                category_code="CATEGORY_I",
                unit="per_unit",
                variant="e-content editor",
            ),
        ]
    )

    # 4. Research guidance, projects and consultancy -------------------------
    guidance_types = ["Research Guidance"]
    project_types = ["Research Projects"]
    rules.extend(
        [
            _rule(
                "UGC2018-4A-PHD-AWARDED",
                "4",
                "Ph.D. degree awarded",
                "10 points per Ph.D. degree awarded. For joint supervision the "
                "official note assigns 70% (7 marks) to the supervisor and "
                "co-supervisor each.",
                _sci("10"),
                guidance_types,
                unit="per_unit",
                variant="Ph.D. awarded",
            ),
            _rule(
                "UGC2018-4A-PHD-SUBMITTED",
                "4",
                "Ph.D. thesis submitted",
                "05 points per Ph.D. thesis submitted.",
                _sci("5"),
                guidance_types,
                unit="per_unit",
                variant="Ph.D. submitted",
            ),
            _rule(
                "UGC2018-4A-MPHIL",
                "4",
                "M.Phil./P.G. dissertation awarded",
                "02 points per M.Phil./P.G. dissertation awarded.",
                _sci("2"),
                guidance_types,
                unit="per_unit",
                variant="M.Phil./P.G. awarded",
            ),
            _rule(
                "UGC2018-4B-PROJECT-COMP-HIGH",
                "4",
                "Research project completed - more than Rs. 10 lakh",
                "10 points for a completed research project with a grant of more "
                "than Rs. 10 lakh.",
                _sci("10"),
                project_types,
                unit="per_project",
                variant="Completed > Rs. 10 lakh",
            ),
            _rule(
                "UGC2018-4B-PROJECT-COMP-LOW",
                "4",
                "Research project completed - less than Rs. 10 lakh",
                "05 points for a completed research project with a grant of less "
                "than Rs. 10 lakh (Rs. 10 lakh exactly is treated as this row "
                "because the official table specifies 'more than' and 'less than').",
                _sci("5"),
                project_types,
                unit="per_project",
                variant="Completed < Rs. 10 lakh",
            ),
            _rule(
                "UGC2018-4C-PROJECT-ONGOING-HIGH",
                "4",
                "Research project ongoing - more than Rs. 10 lakh",
                "05 points for an ongoing research project with a grant of more "
                "than Rs. 10 lakh.",
                _sci("5"),
                project_types,
                unit="per_project",
                variant="Ongoing > Rs. 10 lakh",
            ),
            _rule(
                "UGC2018-4C-PROJECT-ONGOING-LOW",
                "4",
                "Research project ongoing - less than Rs. 10 lakh",
                "02 points for an ongoing research project with a grant of less "
                "than Rs. 10 lakh.",
                _sci("2"),
                project_types,
                unit="per_project",
                variant="Ongoing < Rs. 10 lakh",
            ),
            _rule(
                "UGC2018-4D-CONSULTANCY",
                "4",
                "Consultancy",
                "03 points per consultancy project.",
                _sci("3"),
                ["Consultancy Projects"],
                unit="per_unit",
                variant="Consultancy",
            ),
        ]
    )

    # 5. Patents, policy documents and awards --------------------------------
    rules.extend(
        [
            _rule(
                "UGC2018-5A-PATENT-INT",
                "5",
                "International patent",
                "10 points for an international patent (granted).",
                _sci("10"),
                ["Patents"],
                unit="per_patent",
                variant="International",
            ),
            _rule(
                "UGC2018-5A-PATENT-NAT",
                "5",
                "National patent",
                "07 points for a national patent (granted).",
                _sci("7"),
                ["Patents"],
                unit="per_patent",
                variant="National",
            ),
            _rule(
                "UGC2018-5B-POLICY-INT",
                "5b",
                "Policy document - international body",
                "10 points for a policy document submitted to an international "
                "body/organisation such as UNO/UNESCO/World Bank/IMF.",
                _sci("10"),
                ["Policy Documents"],
                unit="per_unit",
                variant="International body",
            ),
            _rule(
                "UGC2018-5B-POLICY-NAT",
                "5b",
                "Policy document - national government",
                "07 points for a policy document submitted to the Central Government.",
                _sci("7"),
                ["Policy Documents"],
                unit="per_unit",
                variant="Central Government",
            ),
            _rule(
                "UGC2018-5B-POLICY-STATE",
                "5b",
                "Policy document - state government",
                "04 points for a policy document submitted to a State Government.",
                _sci("4"),
                ["Policy Documents"],
                unit="per_unit",
                variant="State Government",
            ),
            _rule(
                "UGC2018-5C-AWARD-INT",
                "5c",
                "International award or fellowship",
                "07 points for an international award or fellowship.",
                _sci("7"),
                ["Research Awards & Fellowships"],
                unit="per_unit",
                variant="International",
            ),
            _rule(
                "UGC2018-5C-AWARD-NAT",
                "5c",
                "National award or fellowship",
                "05 points for a national award or fellowship.",
                _sci("5"),
                ["Research Awards & Fellowships"],
                unit="per_unit",
                variant="National",
            ),
        ]
    )

    # 6. Invited lectures / resource person / conference presentations -------
    conference_types = [
        "Conference Presentations",
        "Seminars & Symposia",
        "National / International Conferences",
    ]
    rules.extend(
        [
            _rule(
                "UGC2018-6-INVITED-ABROAD",
                "6",
                "International conference (abroad)",
                "07 points for an invited lecture, resource person role, paper "
                "presentation or full paper in proceedings at an international "
                "event held abroad.",
                _sci("7"),
                conference_types,
                category_code="CATEGORY_III",
                unit="per_unit",
                variant="International (Abroad)",
            ),
            _rule(
                "UGC2018-6-INVITED-WITHIN",
                "6",
                "International conference (within country)",
                "05 points for an invited lecture, resource person role, paper "
                "presentation or full paper in proceedings at an international "
                "event held within the country.",
                _sci("5"),
                conference_types,
                category_code="CATEGORY_III",
                unit="per_unit",
                variant="International (within country)",
            ),
            _rule(
                "UGC2018-6-INVITED-NATIONAL",
                "6",
                "National conference",
                "03 points for an invited lecture, resource person role, paper "
                "presentation or full paper in proceedings at a national event.",
                _sci("3"),
                conference_types,
                category_code="CATEGORY_III",
                unit="per_unit",
                variant="National",
            ),
            _rule(
                "UGC2018-6-INVITED-STATE",
                "6",
                "State/university conference",
                "02 points for an invited lecture, resource person role, paper "
                "presentation or full paper in proceedings at a state/university "
                "event.",
                _sci("2"),
                conference_types,
                category_code="CATEGORY_III",
                unit="per_unit",
                variant="State/University",
            ),
        ]
    )
    return rules


IMPACT_FACTOR_TIERS = [
    (Decimal("10"), Decimal("30")),
    (Decimal("5"), Decimal("25")),
    (Decimal("2"), Decimal("20")),
    (Decimal("1"), Decimal("15")),
    (Decimal("0"), Decimal("10")),
]


def impact_factor_points(value):
    """Official augmentation table for research papers.

    The table is applied as the augmented paper score (the official wording is
    "would be augmented as follows"), not silently added to the base value.
    A paper in a refereed journal without an impact factor is 5 points.
    """
    try:
        factor = Decimal(str(value))
    except Exception:  # noqa: BLE001
        return None
    if factor < 0:
        return None
    for lower, points in IMPACT_FACTOR_TIERS:
        if factor >= lower:
            return points
    return Decimal("5")


def framework_definition():
    return {
        "framework_id": FRAMEWORK_ID,
        "name": "UGC 2018 Academic/Research Score",
        "short_name": "UGC 2018 ARS",
        "regulation_name": REGULATION_NAME,
        "regulation_year": 2018,
        "amendment_version": (
            "Consolidated with the 2nd Amendment 2023 (30-06-2023), "
            "3rd Amendment 2023 (31-07-2023) and 4th Amendment 2024 (07-06-2024). "
            "These amendments do not alter the Table 2 point values."
        ),
        "status": "active",
        "is_default": True,
        "scope": (
            "Academic/Research Score under Appendix II, Table 2. It is used for "
            "CAS promotion and for the research-score component of direct "
            "recruitment to Associate Professor/Professor. It is not the same as "
            "the legacy 2010 API/PBAS three-category score, nor the Table 3A/3B "
            "shortlisting score used for direct recruitment of Assistant "
            "Professors."
        ),
        "source_url": SOURCE_URL,
        "source_table": SOURCE_TABLE,
        "source_urls": [
            SOURCE_URL,
            "https://www.ugc.gov.in/regulations",
            "https://www.ugc.gov.in/e-book/UGC_Regulation/files/basic-html/page903.html",
            "https://www.ugc.gov.in/pdfnews/5751331_UGC-Regulations-Minimum-Qualifications-2023.pdf",
            "https://www.ugc.gov.in/pdfnews/4299042_Appointment-of-Teachers-and-other-Academic-Staff-amendment-of-UGC-Regulations-2023.pdf",
            "https://www.ugc.gov.in/pdfnews/6079221_4th-Amendment-Minimum-Qualifications-regulations.pdf",
        ],
        "rules_notes": [
            "Research score must be drawn from a minimum of three of the six "
            "Table 2 categories.",
            "The combined score from category 5(b) Policy Document and category 6 "
            "Invited lectures/Resource Person/Paper presentation is capped at 30% "
            "of the total research score.",
            "For two authors, each author receives 70% of the value of the "
            "publication. For more than two authors, the first/principal/"
            "corresponding author receives 70% and each joint author 30%.",
            "For joint supervision, the supervisor and co-supervisor each receive "
            "70% (7 marks for a Ph.D. award).",
            "Joint projects: the Principal Investigator and Co-investigator each "
            "receive 50%.",
            "Impact factor must be determined from the Thomson Reuters/Clarivate "
            "list. The impact-factor augmentation table is applied as the paper's "
            "augmented score.",
        ],
        "profiles": [
            {
                "profile_id": "direct-associate-professor",
                "label": "Direct recruitment - Associate Professor",
                "cadre": "Associate Professor",
                "min_research_score": 75,
                "min_publications": 7,
                "min_categories": 3,
                "source_reference": "UGC Regulations 2018, Associate Professor eligibility, Appendix II Table 2",
                "verification_status": "verified",
            },
            {
                "profile_id": "direct-professor",
                "label": "Direct recruitment - Professor",
                "cadre": "Professor",
                "min_research_score": 120,
                "min_publications": 10,
                "min_categories": 3,
                "source_reference": "UGC Regulations 2018, Professor eligibility, Appendix II Table 2",
                "verification_status": "verified",
            },
            {
                "profile_id": "cas-professor",
                "label": "CAS promotion - Associate Professor to Professor",
                "cadre": "Professor",
                "min_research_score": 110,
                "min_publications": 10,
                "min_categories": 3,
                "source_reference": "UGC Regulations 2018, CAS Clause IV (Academic Level 13A to 14); 110 research score",
                "verification_status": "verified",
            },
            {
                "profile_id": "college-principal",
                "label": "College Principal / Professor's Grade",
                "cadre": "Principal",
                "min_research_score": 110,
                "min_publications": 10,
                "min_categories": 3,
                "source_reference": "UGC Regulations 2018, CAS Clause V (College Principal)",
                "verification_status": "verified",
            },
            {
                "profile_id": "cas-associate-professor",
                "label": "CAS promotion - Assistant Professor (Selection Grade) to Associate Professor",
                "cadre": "Associate Professor",
                "min_research_score": None,
                "min_publications": None,
                "min_categories": 3,
                "source_reference": "UGC Regulations 2018, CAS Clause III. No numeric research-score threshold is prescribed in this clause; the selection committee applies the institutional criteria and Table 1 grading.",
                "verification_status": "advisory",
            },
            {
                "profile_id": "institutional-review",
                "label": "Institutional review (no prescribed minimum)",
                "cadre": "Any",
                "min_research_score": None,
                "min_publications": None,
                "min_categories": 3,
                "source_reference": "Institution-defined review; the UGC 2018 Table 2 calculation and its notes still apply.",
                "verification_status": "advisory",
            },
        ],
        "created_at": now_utc(),
        "updated_at": now_utc(),
    }


def seed_ugc_rules(db=None):
    """Insert/refresh the verified catalogue without deleting admin overrides."""
    db = db if db is not None else get_db()
    framework = framework_definition()
    existing = db.frameworks.find_one({"framework_id": FRAMEWORK_ID})
    if existing:
        # Refresh metadata but keep the document id and any admin-managed
        # default profile selection.
        update = {key: value for key, value in framework.items() if key not in {"_id", "created_at"}}
        db.frameworks.update_one({"framework_id": FRAMEWORK_ID}, {"$set": update})
    else:
        db.frameworks.insert_one(framework)
    for rule in rule_catalogue():
        db.scoring_rules.update_one(
            {"rule_code": rule["rule_code"]},
            {
                "$set": {key: value for key, value in rule.items() if key not in {"created_at"}},
                "$setOnInsert": {"created_at": rule["created_at"]},
            },
            upsert=True,
        )
    return framework
