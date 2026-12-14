from __future__ import annotations

from decimal import Decimal

import pytest
from bson import ObjectId

from app.services.ugc_calculator import (
    calculate_research_score,
    classify_activity,
    parse_amount_inr,
    parse_impact_factor,
)
from app.services.ugc_rules import impact_factor_points, rule_catalogue

RULES = {rule["rule_code"]: rule for rule in rule_catalogue()}


def _activity(
    activity_type,
    data=None,
    *,
    status="Approved",
    category_code="CATEGORY_III",
    units=1,
    document_id=None,
    title="Test activity",
):
    return {
        "_id": ObjectId(),
        "title": title,
        "activity_type": activity_type,
        "category_code": category_code,
        "status": status,
        "duration_or_units": units,
        "document_id": document_id,
        "additional_data": data or {},
    }


def _calc(activities, *, calculation_type="ALL_ACTIVITIES", **kwargs):
    return calculate_research_score(
        activities,
        RULES,
        calculation_type=calculation_type,
        framework=kwargs.pop("framework", {}),
        **kwargs,
    )


def _paper(impact=None, *, authors=None, role=None, status="Approved", document_id=None):
    data = {"publicationType": "Journal Article"}
    if impact is not None:
        data["impactFactor"] = str(impact)
    if authors is not None:
        data["authorCount"] = authors
    if role:
        data["authorshipRole"] = role
    return _activity(
        "Research Publications", data, status=status, document_id=document_id
    )


def test_rule_catalogue_is_complete_and_verified():
    assert len(RULES) >= 30
    for rule in RULES.values():
        assert rule["verification_status"] == "verified"
        assert rule["framework_id"] == "ugc-2018-ars"
        assert rule["source_reference"]
        assert rule["base_score"] >= 0


def test_impact_factor_tiers():
    assert impact_factor_points(Decimal("0.5")) == 10
    assert impact_factor_points(Decimal("1.2")) == 15
    assert impact_factor_points(Decimal("2.4")) == 20
    assert impact_factor_points(Decimal("6")) == 25
    assert impact_factor_points(Decimal("11")) == 30
    assert impact_factor_points("not a number") is None
    assert parse_impact_factor("1.8") == Decimal("1.8")
    assert parse_impact_factor("24 Lakhs") is None


def test_parse_amount_inr():
    assert parse_amount_inr("24 Lakhs") == Decimal("2400000")
    assert parse_amount_inr("2 crore") == Decimal("20000000")
    assert parse_amount_inr("Rs. 5,50,000") == Decimal("550000")
    assert parse_amount_inr("75000") == Decimal("75000")
    assert parse_amount_inr("") is None


def test_research_paper_impact_factor_and_author_shares():
    sole = _calc([_paper(1.8, authors=1)])
    assert sole["total_final_score"] == 15.0

    two_authors = _calc([_paper(None, authors=2)])
    assert two_authors["total_final_score"] == 5.6

    first_of_three = _calc([_paper(None, authors=3, role="First Author")])
    assert first_of_three["total_final_score"] == 5.6

    joint_of_three = _calc([_paper(None, authors=3, role="Co-Author")])
    assert joint_of_three["total_final_score"] == 2.4

    no_factor = _calc([_paper(None, authors=1)])
    assert no_factor["total_final_score"] == 8.0


def test_humanities_paper_base_value():
    result = _calc(
        [_paper(None, authors=1, role="Sole Author")], discipline_group="humanities"
    )
    assert result["total_final_score"] == 10.0


def test_books_and_chapters():
    chapter = _calc(
        [
            _activity(
                "Books and Book Chapters",
                {
                    "publicationType": "Chapter in Edited Book",
                    "authorCount": 2,
                    "authorshipRole": "First Author",
                },
            )
        ]
    )
    assert chapter["total_final_score"] == 3.5

    book = _calc(
        [
            _activity(
                "Books and Book Chapters",
                {
                    "publicationType": "Book - International Publisher",
                    "authorCount": 1,
                },
            )
        ]
    )
    assert book["total_final_score"] == 12.0

    translation = _calc(
        [
            _activity(
                "Books and Book Chapters",
                {
                    "publicationType": "Translation - Book",
                    "authorCount": 1,
                },
            )
        ]
    )
    assert translation["total_final_score"] == 8.0


def test_patents_and_policy_items():
    international = _calc(
        [_activity("Patents", {"patentScope": "International"})]
    )
    assert international["total_final_score"] == 10.0

    national = _calc([_activity("Patents", {"patentScope": "National"})])
    assert national["total_final_score"] == 7.0

    policy = _calc(
        [_activity("Policy Documents", {"scoringItem": "UGC2018-5B-POLICY-NAT"})]
    )
    assert policy["total_final_score"] == 7.0

    award = _calc(
        [_activity("Research Awards & Fellowships", {"awardLevel": "International"})]
    )
    assert award["total_final_score"] == 7.0


def test_research_projects_thresholds_and_roles():
    completed_high = _calc(
        [
            _activity(
                "Research Projects",
                {"projectStatus": "Completed", "projectAmount": "24 Lakhs"},
            )
        ]
    )
    assert completed_high["total_final_score"] == 10.0
    assert completed_high["activities_breakdown"][0]["rule_code"] == (
        "UGC2018-4B-PROJECT-COMP-HIGH"
    )

    completed_low = _calc(
        [
            _activity(
                "Research Projects",
                {"projectStatus": "Completed", "projectAmount": "5 Lakhs"},
            )
        ]
    )
    assert completed_low["total_final_score"] == 5.0

    ongoing_high = _calc(
        [
            _activity(
                "Research Projects",
                {"projectStatus": "Ongoing", "projectAmount": "24 Lakhs"},
            )
        ]
    )
    assert ongoing_high["total_final_score"] == 5.0

    ongoing_low = _calc(
        [
            _activity(
                "Research Projects",
                {"projectStatus": "Ongoing", "projectAmount": "2 Lakhs"},
            )
        ]
    )
    assert ongoing_low["total_final_score"] == 2.0

    co_pi = _calc(
        [
            _activity(
                "Research Projects",
                {
                    "projectStatus": "Completed",
                    "projectAmount": "24 Lakhs",
                    "projectRole": "Co-PI",
                },
            )
        ]
    )
    assert co_pi["total_final_score"] == 5.0

    missing_amount = _calc(
        [_activity("Research Projects", {"projectStatus": "Ongoing"})]
    )
    assert missing_amount["total_final_score"] == 2.0
    assert any(
        "grant amount was not supplied" in warning
        for warning in missing_amount["activities_breakdown"][0]["warnings"]
    )

    consultancy = _calc([_activity("Consultancy Projects", {})])
    assert consultancy["total_final_score"] == 3.0


def test_research_guidance():
    awarded = _calc(
        [
            _activity(
                "Research Guidance",
                {"guidanceDegree": "Ph.D.", "guidanceStatus": "Awarded"},
            )
        ]
    )
    assert awarded["total_final_score"] == 10.0

    submitted = _calc(
        [
            _activity(
                "Research Guidance",
                {"guidanceDegree": "Ph.D.", "guidanceStatus": "Submitted"},
            )
        ]
    )
    assert submitted["total_final_score"] == 5.0

    mphil = _calc(
        [
            _activity(
                "Research Guidance",
                {"guidanceDegree": "M.Phil.", "guidanceStatus": "Awarded"},
            )
        ]
    )
    assert mphil["total_final_score"] == 2.0

    joint = _calc(
        [
            _activity(
                "Research Guidance",
                {
                    "guidanceDegree": "Ph.D.",
                    "guidanceStatus": "Awarded",
                    "supervisionRole": "Co-Supervisor",
                },
            )
        ]
    )
    assert joint["total_final_score"] == 7.0


def test_conference_classification_and_non_scoring_activity():
    abroad = _calc(
        [
            _activity(
                "Conference Presentations",
                {"conferenceLevel": "International (Abroad)", "role": "Paper Presentation"},
            )
        ]
    )
    assert abroad["total_final_score"] == 7.0

    state = _calc(
        [
            _activity(
                "Conference Presentations",
                {
                    "conferenceLevel": "State / University",
                    "role": "Invited Lecture",
                },
            )
        ]
    )
    assert state["total_final_score"] == 2.0

    participant = _calc(
        [
            _activity(
                "Seminars & Symposia",
                {"conferenceLevel": "National", "role": "Participant"},
            )
        ]
    )
    assert participant["total_final_score"] == 0.0
    assert participant["activities_breakdown"][0]["rule_code"] is None
    assert any(
        "not a Table 2 scoring item" in warning
        for warning in participant["activities_breakdown"][0]["warnings"]
    )

    workshop = _calc([_activity("Workshops / FDPs", {})])
    assert workshop["total_final_score"] == 0.0


def test_teaching_and_mooc_items():
    pedagogy = _calc(
        [
            _activity(
                "Innovative Teaching Methods",
                {},
                category_code="CATEGORY_I",
            )
        ]
    )
    assert pedagogy["total_final_score"] == 5.0
    assert pedagogy["categories"][0]["category_code"] == "CATEGORY_I"

    curriculum = _calc(
        [
            _activity(
                "Curriculum Development / BOS",
                {},
                category_code="CATEGORY_I",
                units=3,
            )
        ]
    )
    assert curriculum["total_final_score"] == 6.0

    mooc = _calc(
        [
            _activity(
                "Teaching Materials Preparation",
                {
                    "scoringItem": "UGC2018-3C-MOOC-COMPLETE",
                    "credits": 3,
                },
                category_code="CATEGORY_I",
            )
        ]
    )
    assert mooc["total_final_score"] == 15.0


def test_explicit_rule_code_and_unknown_rule():
    explicit = _calc(
        [
            _activity(
                "Anything",
                {"scoringItem": "UGC2018-1-RP", "authorCount": 1},
            )
        ]
    )
    assert explicit["activities_breakdown"][0]["rule_code"] == "UGC2018-1-RP"

    unknown = _calc([_activity("Anything", {"scoringItem": "UGC2018-9-ZZZ"})])
    assert unknown["total_final_score"] == 0.0
    assert any(
        "not present in the verified catalogue" in warning
        for warning in unknown["activities_breakdown"][0]["warnings"]
    )


def test_official_requires_approved_and_verified_evidence():
    verified_doc = ObjectId()
    pending_doc = ObjectId()
    documents = [
        {"_id": verified_doc, "verification_status": "Verified"},
        {"_id": pending_doc, "verification_status": "Pending"},
    ]
    actions = [
        _paper(2.0, authors=1, document_id=verified_doc),
        _paper(2.0, authors=1, document_id=pending_doc),
        _paper(2.0, authors=1, status="Pending", document_id=verified_doc),
        _paper(2.0, authors=1, status="Rejected", document_id=verified_doc),
    ]

    official = _calc(
        actions,
        calculation_type="VERIFIED_ONLY",
        documents=documents,
        require_verified_evidence=True,
    )
    assert official["total_final_score"] == 20.0
    assert official["missing_information"]

    provisional = _calc(actions, calculation_type="ALL_ACTIVITIES")
    assert provisional["total_final_score"] == 60.0

    without_gate = _calc(
        actions,
        calculation_type="VERIFIED_ONLY",
        documents=documents,
        require_verified_evidence=False,
    )
    assert without_gate["total_final_score"] == 40.0


def test_combined_thirty_percent_cap():
    result = _calc(
        [
            _paper(12, authors=1),
            _activity("Policy Documents", {"scoringItem": "UGC2018-5B-POLICY-INT"}),
            _activity(
                "Conference Presentations",
                {"conferenceLevel": "International (Abroad)", "role": "Paper Presentation"},
            ),
        ]
    )
    assert result["combined_cap_applied"] is True
    assert result["total_final_score"] < 47
    assert result["total_final_score"] == pytest.approx(42.85, abs=0.02)
    assert result["combined_cap_group_score"] == pytest.approx(12.86, abs=0.02)
    assert any("30%" in warning for warning in result["warnings"])
    capped_items = [
        item
        for item in result["activities_breakdown"]
        if item["group"] in {"5b", "6"}
    ]
    assert all(
        any("30% combined cap" in warning for warning in item["warnings"])
        for item in capped_items
    )


def test_minimum_three_categories_warning_and_counts():
    result = _calc([_paper(2.0, authors=1)])
    assert result["categories_with_score"] == 1
    assert any("minimum of three" in warning for warning in result["warnings"])

    three = _calc(
        [
            _paper(2.0, authors=1),
            _activity(
                "Innovative Teaching Methods", {}, category_code="CATEGORY_I"
            ),
            _activity(
                "Books and Book Chapters",
                {"publicationType": "Chapter in Edited Book", "authorCount": 1},
            ),
        ]
    )
    assert three["categories_with_score"] == 3
    assert not any("minimum of three" in warning for warning in three["warnings"])


def test_eligibility_profile_checks():
    framework = {
        "framework_id": "ugc-2018-ars",
        "profiles": [
            {
                "profile_id": "direct-associate",
                "label": "Direct recruitment - Associate Professor",
                "cadre": "Associate Professor",
                "min_research_score": 75,
                "min_publications": 7,
                "min_categories": 3,
                "verification_status": "verified",
                "source_reference": "UGC 2018",
            }
        ],
    }
    activities = [_paper(12, authors=1) for _ in range(7)]
    activities.append(
        _activity("Innovative Teaching Methods", {}, category_code="CATEGORY_I")
    )
    activities.append(
        _activity(
            "Books and Book Chapters",
            {"publicationType": "Chapter in Edited Book", "authorCount": 1},
        )
    )

    result = _calc(activities, framework=framework, profile_id="direct-associate")
    assert result["total_final_score"] >= 75
    assert result["research_paper_count"] == 7
    assert len(result["eligibility"]["checks"]) >= 3
    assert result["eligibility"]["status"] == "eligible"

    weak = _calc([_paper(None, authors=1)], framework=framework, profile_id="direct-associate")
    assert weak["eligibility"]["status"] == "not_eligible"
    failing = [check for check in weak["eligibility"]["checks"] if not check["passed"]]
    assert failing

    advisory_framework = {
        "framework_id": "ugc-2018-ars",
        "profiles": [
            {
                "profile_id": "cas-assistant-associate",
                "min_research_score": None,
                "verification_status": "advisory",
            }
        ],
    }
    advisory = _calc(
        [_paper(2.0, authors=1)], framework=advisory_framework, profile_id="cas-assistant-associate"
    )
    assert advisory["eligibility"]["status"] == "advisory"


def test_institutional_category_cap_and_defaults():
    categories = [
        {"category_code": "CATEGORY_III", "max_score_limit": 20, "name": "Research"},
        {"category_code": "CATEGORY_I", "max_score_limit": None, "name": "Teaching"},
        {"category_code": "CATEGORY_II", "name": "Co-curricular"},
    ]
    result = _calc([_paper(12, authors=1)], categories=categories)
    assert result["total_final_score"] == 20.0
    cat3 = next(
        cat for cat in result["categories"] if cat["category_code"] == "CATEGORY_III"
    )
    assert cat3["cap_applied"] == 20.0
    assert any("Institution category cap" in warning for warning in result["warnings"])

    uncapped = _calc([_paper(12, authors=1)], categories=categories[:1] + [])
    assert uncapped["total_final_score"] == 20.0

    no_cap = _calc(
        [_paper(12, authors=1)],
        categories=[{"category_code": "CATEGORY_III", "max_score_limit": None}],
    )
    assert no_cap["total_final_score"] == 30.0


def test_classify_activity_helpers():
    code, warnings = classify_activity(
        _activity("Research Publications", {"publicationType": "Book - National Publisher"})
    )
    assert code == "UGC2018-2A-BOOK-NAT"
    assert warnings == []

    code, warnings = classify_activity(_activity("Patents", {}))
    assert code == "UGC2018-5A-PATENT-NAT"
    assert warnings

    code, warnings = classify_activity(
        _activity("Teaching Materials Preparation", {"contentType": "e-content module"})
    )
    assert code == "UGC2018-3D-ECONTENT-MODULE"

    code, warnings = classify_activity(_activity("Teaching Materials Preparation", {}))
    assert code is None
    assert warnings
