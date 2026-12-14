"""UGC 2018 Academic/Research Score calculation.

This module is deliberately free of Flask request/response objects.  It accepts
plain activity documents, the verified rule catalogue and configuration, and
returns a fully auditable breakdown.  Persistence is handled by
``calculation_service.py``.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from app.services.ugc_rules import (
    FRAMEWORK_ID,
    RULE_VERSION,
    impact_factor_points,
    q,
)

TWO_PLACES = Decimal("0.01")
GROUP_ORDER = ["1", "2", "3", "4", "5", "5b", "5c", "6"]
GROUP_CAP_GROUPS = {"5b", "6"}
VALID_STATUSES = {"Draft", "Pending", "Approved", "Rejected"}


def _decimal(value):
    try:
        return Decimal(str(value))
    except Exception:  # noqa: BLE001
        return Decimal("0")


def _norm(text):
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def parse_amount_inr(value):
    """Parse Indian grant/consultancy amounts such as '18.5 Lakhs' or '2 crore'."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    text = str(value).lower().replace(",", "").replace("₹", "").replace("rs.", "")
    text = text.replace("inr", "").strip()
    match = re.search(r"(\d+(?:\.\d+)?)", text)
    if not match:
        return None
    amount = Decimal(match.group(1))
    if "crore" in text:
        amount *= Decimal("10000000")
    elif "lakh" in text or "lac" in text:
        amount *= Decimal("100000")
    elif "thousand" in text:
        amount *= Decimal("1000")
    return amount


def parse_impact_factor(value):
    if value in (None, ""):
        return None
    text = str(value).lower()
    if any(token in text for token in ("lakh", "crore", "grant", "amount", "rs.", "₹")):
        return None
    match = re.search(r"(\d+(?:\.\d+)?)", text)
    if not match:
        return None
    return Decimal(match.group(1))


def _status(activity):
    raw = str(activity.get("status") or "Draft").strip()
    mapping = {
        "draft": "Draft",
        "pending": "Pending",
        "submitted": "Pending",
        "approved": "Approved",
        "rejected": "Rejected",
    }
    return mapping.get(raw.lower(), "Draft")


def _data(activity):
    return activity.get("additional_data") or activity.get("additionalData") or {}


def _first(data, *keys, default=None):
    for key in keys:
        value = data.get(key)
        if value not in (None, ""):
            return value
    return default


def _publication_rule(data):
    raw = _norm(
        _first(
            data,
            "publicationType",
            "publicationCategory",
            "bookType",
            default="Journal Article",
        )
    )
    if "translation" in raw and "book" in raw:
        return "UGC2018-2B-TRANS-BOOK", []
    if "translation" in raw:
        return "UGC2018-2B-TRANS-CHAPTER", []
    if "chapter" in raw:
        return "UGC2018-2A-CHAPTER", []
    # Check "international" before "national": the word "international"
    # contains the substring "national".
    if "editor" in raw:
        if "national" in raw and "international" not in raw:
            return "UGC2018-2A-EDITOR-NAT", []
        return "UGC2018-2A-EDITOR-INT", []
    if "book" in raw:
        if "national" in raw and "international" not in raw:
            return "UGC2018-2A-BOOK-NAT", []
        return "UGC2018-2A-BOOK-INT", []
    return "UGC2018-1-RP", []


def classify_activity(activity):
    """Map a free-form activity to a verified Table 2 rule.

    Returns ``(rule_code, warnings)``.  A ``None`` rule code means the activity
    is retained in the profile but is not part of the 2018 Academic/Research
    Score (for example attendance at a workshop).
    """
    data = _data(activity)
    activity_type = _norm(activity.get("activity_type") or activity.get("activityType"))
    warnings = []

    explicit = _first(data, "scoringItem", "ruleCode", "ugcItem")
    if explicit:
        code = str(explicit).strip().upper()
        if code.startswith("UGC2018-"):
            return code, []
        if code.startswith("UGC2018"):
            return "UGC2018-" + code[7:], []

    if activity_type in {"research publications", "research publication"}:
        return _publication_rule(data)

    if activity_type in {"books and book chapters", "books book chapters"}:
        return _publication_rule(data)

    if activity_type == "patents":
        scope = _norm(_first(data, "patentScope", "scope", "level", default=""))
        if not scope:
            haystack = _norm(
                f"{activity.get('title', '')} {activity.get('description', '')} "
                f"{data.get('journalOrPublisher', '')}"
            )
            if "international" in haystack or "pct" in haystack or "wipo" in haystack:
                scope = "international"
                warnings.append(
                    "Patent scope was inferred as international from the activity text; "
                    "verify the granted patent document."
                )
            else:
                scope = "national"
                warnings.append(
                    "Patent scope was not supplied; the national row was applied. "
                    "Select International/National in the activity form to remove this warning."
                )
        return (
            "UGC2018-5A-PATENT-INT" if "international" in scope else "UGC2018-5A-PATENT-NAT",
            warnings,
        )

    if activity_type in {"research projects", "research project"}:
        status = _norm(_first(data, "projectStatus", "projectStage", default="ongoing"))
        amount = parse_amount_inr(
            _first(data, "projectAmount", "grantAmount", "amount", default=None)
        )
        if amount is None:
            amount = parse_amount_inr(data.get("impactFactor"))
        if amount is None:
            warnings.append(
                "Project grant amount was not supplied; the 'less than Rs. 10 lakh' "
                "row was applied. Enter the sanctioned amount to confirm the row."
            )
            high = False
        else:
            high = amount > Decimal("1000000")
        completed = "complet" in status
        if completed:
            code = "UGC2018-4B-PROJECT-COMP-HIGH" if high else "UGC2018-4B-PROJECT-COMP-LOW"
        else:
            code = "UGC2018-4C-PROJECT-ONGOING-HIGH" if high else "UGC2018-4C-PROJECT-ONGOING-LOW"
        return code, warnings

    if activity_type in {"research guidance", "research supervision"}:
        degree = _norm(_first(data, "guidanceDegree", "degree", default="ph d"))
        status = _norm(_first(data, "guidanceStatus", "thesisStatus", default="submitted"))
        if "m phil" in degree or "pg" in degree or "dissertation" in degree:
            return "UGC2018-4A-MPHIL", warnings
        if "submit" in status and "award" not in status:
            return "UGC2018-4A-PHD-SUBMITTED", warnings
        return "UGC2018-4A-PHD-AWARDED", warnings

    if activity_type in {"consultancy projects", "consultancy"}:
        return "UGC2018-4D-CONSULTANCY", warnings

    if activity_type in {"research awards fellowships", "research awards and fellowships"}:
        level = _norm(_first(data, "awardLevel", "level", default="national"))
        return (
            "UGC2018-5C-AWARD-INT" if "international" in level else "UGC2018-5C-AWARD-NAT",
            warnings,
        )

    if activity_type in {"conference presentations", "seminars symposia",
                         "national international conferences"}:
        level = _norm(_first(data, "conferenceLevel", "level", default="national"))
        if activity_type in {"seminars symposia", "national international conferences"}:
            role = _norm(_first(data, "role", default="participant"))
            if role and role not in {"participant"}:
                pass  # invited/resource roles can be scored
            elif "present" not in role:
                warnings.append(
                    "Attendance/participation in a seminar or conference is not a "
                    "Table 2 scoring item unless it was an invited lecture, resource "
                    "person role or paper presentation."
                )
                return None, warnings
        if "abroad" in level:
            return "UGC2018-6-INVITED-ABROAD", warnings
        if "within" in level:
            return "UGC2018-6-INVITED-WITHIN", warnings
        if "state" in level or "university" in level:
            return "UGC2018-6-INVITED-STATE", warnings
        return "UGC2018-6-INVITED-NATIONAL", warnings

    # Table 2 item 3 / item 6 activities can also be recorded in Category I/II.
    if activity_type == "innovative teaching methods":
        return "UGC2018-3A-PEDAGOGY", warnings
    if activity_type == "curriculum development bos":
        return "UGC2018-3B-CURRICULUM", warnings
    if activity_type == "teaching materials preparation":
        content_type = _norm(_first(data, "contentType", "eContentType", default=""))
        if "complete" in content_type and "e" in content_type:
            return "UGC2018-3D-ECONTENT-COURSE", warnings
        if "module" in content_type and "e" in content_type:
            return "UGC2018-3D-ECONTENT-MODULE", warnings
        if "edit" in content_type:
            return "UGC2018-3D-ECONTENT-EDITOR", warnings
        if "contrib" in content_type:
            return "UGC2018-3D-ECONTENT-CONTRIB", warnings
        warnings.append(
            "Teaching material preparation is retained as a teaching record. To "
            "score it under Table 2 item 3, specify the e-content/MOOC sub-type."
        )
        return None, warnings

    warnings.append(
        "This activity type is not a UGC 2018 Table 2 scoring item. It is retained "
        "in the profile but contributes zero to the Academic/Research Score."
    )
    return None, warnings


def _author_multiplier(activity, data, warnings):
    role = _norm(_first(data, "authorshipRole", "authorRole", "role", default=""))
    count_raw = _first(data, "authorCount", "numberOfAuthors", default=None)
    try:
        count = int(count_raw) if count_raw not in (None, "") else None
    except (TypeError, ValueError):
        count = None

    if any(token in role for token in ("sole", "single")):
        return Decimal("1")
    if count == 1:
        return Decimal("1")
    if count == 2:
        return Decimal("0.70")
    if count and count > 2:
        if any(token in role for token in ("first", "corresponding", "principal", "main")):
            return Decimal("0.70")
        return Decimal("0.30")
    if any(token in role for token in ("first", "corresponding", "principal", "main")):
        warnings.append(
            "Number of authors was not supplied; the 70% first/principal/"
            "corresponding-author share was applied."
        )
        return Decimal("0.70")
    if "co author" in role or role == "coauthor":
        warnings.append(
            "Number of authors was not supplied; the 30% joint-author share was applied."
        )
        return Decimal("0.30")
    warnings.append(
        "Authorship role/count was not supplied; the 70% first-author share was "
        "applied provisionally."
    )
    return Decimal("0.70")


def _project_multiplier(activity, data, warnings):
    role = _norm(_first(data, "projectRole", "role", default="principal investigator"))
    if "co" in role:
        return Decimal("0.50")
    if "joint" in role:
        return Decimal("0.50")
    if "principal" in role or "pi" == role:
        return Decimal("1")
    warnings.append(
        "Project role was not clearly supplied; the full Principal Investigator "
        "share was applied provisionally."
    )
    return Decimal("1")


def _guidance_multiplier(activity, data, warnings):
    role = _norm(_first(data, "supervisionRole", "role", default="supervisor"))
    if "co" in role or "joint" in role:
        return Decimal("0.70")
    return Decimal("1")


def _evidence_status(activity, documents_by_id):
    doc_id = activity.get("document_id")
    if not doc_id:
        return "Missing", "No supporting document is linked to this activity."
    doc = documents_by_id.get(str(doc_id))
    if not doc:
        return "Missing", "The linked supporting document could not be found."
    status = str(doc.get("verification_status") or "Pending").lower()
    if status == "verified":
        return "Verified", None
    if status == "rejected":
        return "Rejected", "The linked supporting document was rejected."
    return "Pending", "The linked supporting document is awaiting verification."


def calculate_research_score(
    activities,
    rules_by_code,
    *,
    categories=None,
    discipline_group="science",
    calculation_type="VERIFIED_ONLY",
    framework=None,
    profile_id=None,
    documents=None,
    require_verified_evidence=True,
):
    """Calculate a complete UGC 2018 Academic/Research Score.

    ``activities`` may contain any status; ``VERIFIED_ONLY`` only awards points
    to Approved activities with verified evidence (when required).
    """
    calculation_type = str(calculation_type or "VERIFIED_ONLY").upper()
    if calculation_type not in {"VERIFIED_ONLY", "ALL_ACTIVITIES"}:
        raise ValueError("calculation_type must be VERIFIED_ONLY or ALL_ACTIVITIES.")

    framework = framework or {}
    documents_by_id = {str(doc["_id"]): doc for doc in (documents or [])}
    discipline_group = (discipline_group or "science").lower()
    category_names = {
        (cat or {}).get("category_code"): (cat or {}).get("name")
        for cat in (categories or [])
    }
    default_names = {
        "CATEGORY_I": "Category I - Teaching, Learning and Evaluation",
        "CATEGORY_II": "Category II - Co-curricular, Extension and Professional Development",
        "CATEGORY_III": "Category III - Research and Academic Contributions",
    }

    scored = []
    global_warnings = []
    missing_information = []
    rule_versions = set()

    for activity in activities:
        status = _status(activity)
        category_code = activity.get("category_code") or "CATEGORY_III"
        rule_code, warnings = classify_activity(activity)
        rule = rules_by_code.get(rule_code) if rule_code else None
        data = _data(activity)

        if rule_code and not rule:
            warnings.append(
                f"Scoring rule {rule_code} is not present in the verified catalogue; "
                "the activity was not scored."
            )

        evidence_status, evidence_warning = _evidence_status(activity, documents_by_id)
        if evidence_warning:
            warnings.append(evidence_warning)

        raw = Decimal("0")
        multiplier = Decimal("1")
        units = _decimal(activity.get("duration_or_units") or activity.get("units") or 1)
        if units <= 0:
            units = Decimal("1")

        if rule:
            base = Decimal(str(rule.get("base_score") or 0))
            if rule_code == "UGC2018-1-RP":
                base = Decimal("8") if discipline_group == "science" else Decimal("10")

            if rule.get("scoring_unit") == "fixed":
                units = Decimal("1")

            # Impact-factor augmentation applies only to research papers.
            if rule_code == "UGC2018-1-RP":
                factor = parse_impact_factor(_first(data, "impactFactor", "impact_factor"))
                if factor is not None:
                    points = impact_factor_points(factor)
                    if points is not None:
                        base = points
                        warnings.append(
                            f"Impact factor {factor} applied from the official "
                            "augmentation table; the augmented point value replaces "
                            "the base paper value."
                        )
                else:
                    warnings.append(
                        "No impact factor supplied; the peer-reviewed/UGC-listed "
                        "base value was applied."
                    )
                multiplier = _author_multiplier(activity, data, warnings)
            elif rule.get("group") == "2":
                multiplier = _author_multiplier(activity, data, warnings)
            elif rule_code.startswith("UGC2018-4A"):
                multiplier = _guidance_multiplier(activity, data, warnings)
            elif rule_code.startswith("UGC2018-4B") or rule_code.startswith("UGC2018-4C"):
                multiplier = _project_multiplier(activity, data, warnings)

            # MOOC/e-content credits: 5 marks per credit (MOOC complete) and
            # 2 marks per credit (course coordinator) for courses under 4 credits.
            credits = _first(data, "credits", "creditCount", default=None)
            if credits not in (None, "") and rule_code in {
                "UGC2018-3C-MOOC-COMPLETE",
                "UGC2018-3C-MOOC-COORD",
            }:
                try:
                    credit_value = Decimal(str(credits))
                    per_credit = Decimal("5") if "COMPLETE" in rule_code else Decimal("2")
                    if credit_value < 4:
                        base = min(base, per_credit * credit_value)
                        units = Decimal("1")
                        warnings.append(
                            f"{credit_value} credits applied at {per_credit} marks/credit."
                        )
                except Exception:  # noqa: BLE001
                    pass

            raw = q(base * units * multiplier)
            rule_versions.add(str(rule.get("rule_version") or RULE_VERSION))

            if rule.get("max_score_per_activity") is not None:
                cap = Decimal(str(rule["max_score_per_activity"]))
                if raw > cap:
                    warnings.append(
                        f"Institution cap of {cap} applied to this activity."
                    )
                    raw = q(cap)

        # Eligibility and evidence gating.
        eligible = Decimal("0")
        if status == "Rejected":
            warnings.append("Rejected activity: no score is awarded.")
        elif calculation_type == "VERIFIED_ONLY":
            if status != "Approved":
                warnings.append(
                    "Only HOD-approved activities are eligible in a verified calculation."
                )
            elif require_verified_evidence and rule and rule.get("requires_evidence"):
                if evidence_status != "Verified":
                    warnings.append(
                        "Verified evidence is required for an official calculation; "
                        "the activity is excluded until the document is verified."
                    )
                else:
                    eligible = raw
            else:
                eligible = raw
        else:
            # Provisional calculation: pending/draft records may be previewed.
            if status in {"Pending", "Draft"}:
                warnings.append(
                    "Provisional preview: this activity is not yet approved."
                )
            eligible = raw

        if rule and status == "Approved" and raw > 0 and evidence_status != "Verified":
            missing_information.append(
                f"{activity.get('title') or 'Activity'}: verified supporting evidence."
            )

        scored.append(
            {
                "activity_id": activity.get("_id"),
                "title": activity.get("title"),
                "activity_type": activity.get("activity_type"),
                "category_code": category_code,
                "category_name": category_names.get(category_code)
                or default_names.get(category_code, category_code),
                "group": rule.get("group") if rule else None,
                "group_label": rule.get("group_label") if rule else None,
                "rule_code": rule_code if rule else None,
                "rule_version": rule.get("rule_version") if rule else None,
                "source_reference": rule.get("source_reference") if rule else None,
                "source_url": rule.get("source_url") if rule else None,
                "rule_description": rule.get("description") if rule else None,
                "base_score": float(base) if rule else 0.0,
                "units": float(units),
                "multiplier": float(multiplier),
                "raw_score": float(raw),
                "eligible_score": float(q(eligible)),
                "final_score": float(q(eligible)),  # adjusted after the combined cap
                "status": status,
                "evidence_status": evidence_status,
                "warnings": warnings,
                "impact_factor": (
                    float(parse_impact_factor(_first(data, "impactFactor", "impact_factor")))
                    if rule_code == "UGC2018-1-RP"
                    and parse_impact_factor(_first(data, "impactFactor", "impact_factor"))
                    is not None
                    else None
                ),
            }
        )

    # Combined 30% cap on categories 5(b) Policy Document and 6 Invited lectures.
    total_before = sum(Decimal(str(item["eligible_score"])) for item in scored)
    capped_total = sum(
        Decimal(str(item["eligible_score"]))
        for item in scored
        if item.get("group") not in GROUP_CAP_GROUPS
    )
    cap_group_total = sum(
        Decimal(str(item["eligible_score"]))
        for item in scored
        if item.get("group") in GROUP_CAP_GROUPS
    )
    combined_cap_applied = False
    allowed_cap_group = cap_group_total
    if cap_group_total > 0:
        if capped_total <= 0:
            # With no non-capped activities there is no meaningful "total
            # research score" base for a 30% cap.  Keep the scores visible and
            # explain why the cap was not triggered; the minimum-three-
            # categories rule still applies.
            global_warnings.append(
                "The 30% combined cap for Policy Document [5(b)] and Invited "
                "lectures [6] was not triggered because no other Table 2 "
                "category contributes to the total research score."
            )
        # Solve total = other + min(cap_group, 0.30 * total).
        elif cap_group_total <= (Decimal("0.30") * total_before):
            final_total = total_before
        else:
            final_total = (capped_total / Decimal("0.70")).quantize(
                TWO_PLACES, rounding=ROUND_HALF_UP
            )
            allowed_cap_group = (Decimal("0.30") * final_total).quantize(
                TWO_PLACES, rounding=ROUND_HALF_UP
            )
            combined_cap_applied = True
            global_warnings.append(
                "The combined score for Policy Document [5(b)] and Invited "
                "lectures/Resource Person/Paper presentation [6] was capped at 30% "
                "of the total research score, as required by the UGC 2018 Table 2 notes."
            )
            scale = (
                allowed_cap_group / cap_group_total
                if cap_group_total > 0
                else Decimal("0")
            )
            for item in scored:
                if item.get("group") in GROUP_CAP_GROUPS:
                    item["final_score"] = float(
                        (Decimal(str(item["eligible_score"])) * scale).quantize(
                            TWO_PLACES, rounding=ROUND_HALF_UP
                        )
                    )
                    item["warnings"].append(
                        "Activity score reduced by the 30% combined cap for "
                        "Policy Document and Invited lectures/Paper presentation."
                    )

    # Recompute category totals using the adjusted activity finals.
    category_totals = {}
    for item in scored:
        code = item["category_code"]
        bucket = category_totals.setdefault(
            code,
            {
                "category_code": code,
                "name": item["category_name"],
                "raw_score": Decimal("0"),
                "eligible_score": Decimal("0"),
                "final_score": Decimal("0"),
                "activity_count": 0,
                "approved_count": 0,
                "items": [],
            },
        )
        bucket["raw_score"] += Decimal(str(item["raw_score"]))
        bucket["eligible_score"] += Decimal(str(item["eligible_score"]))
        bucket["final_score"] += Decimal(str(item["final_score"]))
        bucket["activity_count"] += 1
        if item["status"] == "Approved":
            bucket["approved_count"] += 1
        bucket["items"].append(item)

    # Institutional per-category caps, when configured by an administrator.
    # The UGC 2018 Table 2 itself prescribes no category cap; the only UGC caps
    # are the per-activity values and the 30% combined cap above.  Leaving
    # ``max_score_limit`` unset means "no institutional cap".
    category_limits = {}
    for category in (categories or []):
        limit = category.get("max_score_limit")
        if limit is not None:
            try:
                category_limits[category.get("category_code")] = Decimal(str(limit))
            except Exception:  # noqa: BLE001
                pass

    ordered_codes = ["CATEGORY_I", "CATEGORY_II", "CATEGORY_III"]
    extra_codes = [code for code in category_totals if code not in ordered_codes]
    categories_out = []
    for code in ordered_codes + extra_codes:
        bucket = category_totals.get(code)
        if not bucket:
            bucket = {
                "category_code": code,
                "name": default_names.get(code, code),
                "raw_score": Decimal("0"),
                "eligible_score": Decimal("0"),
                "final_score": Decimal("0"),
                "activity_count": 0,
                "approved_count": 0,
                "items": [],
            }
        cap_value = category_limits.get(code)
        cap_applied = None
        if cap_value is not None and bucket["final_score"] > cap_value:
            scale = (
                cap_value / bucket["final_score"]
                if bucket["final_score"] > 0
                else Decimal("0")
            )
            for item in bucket["items"]:
                item["final_score"] = float(
                    (Decimal(str(item["final_score"])) * scale).quantize(
                        TWO_PLACES, rounding=ROUND_HALF_UP
                    )
                )
                item["warnings"].append(
                    f"Institution category cap of {cap_value} applied."
                )
            bucket["final_score"] = cap_value
            cap_applied = float(cap_value)
            global_warnings.append(
                f"Institution category cap of {cap_value} applied to {code}."
            )
        categories_out.append(
            {
                "category_code": bucket["category_code"],
                "name": bucket["name"],
                "raw_score": float(q(bucket["raw_score"])),
                "eligible_score": float(q(bucket["eligible_score"])),
                "final_score": float(q(bucket["final_score"])),
                "cap_applied": cap_applied,
                "min_score_required": category_limits.get(code, None)
                and next(
                    (
                        category.get("min_score_required")
                        for category in (categories or [])
                        if category.get("category_code") == code
                    ),
                    None,
                ),
                "activity_count": bucket["activity_count"],
                "approved_count": bucket["approved_count"],
                "items": bucket["items"],
                "scoring_note": (
                    "Scores are UGC 2018 Table 2 points. Activities that are not "
                    "Table 2 items are retained with zero points."
                ),
            }
        )

    groups_with_score = {
        item.get("group")
        for item in scored
        if Decimal(str(item["final_score"])) > 0 and item.get("group")
    }
    research_papers = [
        item
        for item in scored
        if item.get("rule_code") == "UGC2018-1-RP"
        and Decimal(str(item["final_score"])) > 0
    ]

    total_raw = q(sum(Decimal(str(item["raw_score"])) for item in scored))
    total_eligible = q(sum(Decimal(str(item["eligible_score"])) for item in scored))
    total_final = q(sum(Decimal(str(item["final_score"])) for item in scored))

    profiles = framework.get("profiles") or []
    profile = next(
        (item for item in profiles if item.get("profile_id") == profile_id), None
    )
    if profile is None:
        profile = next(
            (item for item in profiles if item.get("profile_id") == "institutional-review"),
            None,
        )
    eligibility = _eligibility(
        profile,
        total_final=total_final,
        research_paper_count=len(research_papers),
        groups_with_score=groups_with_score,
        combined_cap_applied=combined_cap_applied,
        missing_information=missing_information,
    )

    if len(groups_with_score) < 3:
        global_warnings.append(
            "UGC 2018 Table 2 requires the research score to be drawn from a "
            f"minimum of three of the six categories; this calculation covers "
            f"{len(groups_with_score)}."
        )

    return {
        "framework_id": framework.get("framework_id") or FRAMEWORK_ID,
        "framework_name": framework.get("name") or "UGC 2018 Academic/Research Score",
        "calculation_type": calculation_type,
        "discipline_group": discipline_group,
        "rule_version": " | ".join(sorted(rule_versions)) if rule_versions else RULE_VERSION,
        "rule_versions": sorted(rule_versions) if rule_versions else [RULE_VERSION],
        "total_raw_score": float(total_raw),
        "total_eligible_score": float(total_eligible),
        "total_final_score": float(total_final),
        "combined_cap_applied": combined_cap_applied,
        "combined_cap_group_score": float(q(allowed_cap_group)),
        "categories": categories_out,
        "activities_breakdown": scored,
        "research_paper_count": len(research_papers),
        "categories_with_score": len(groups_with_score),
        "eligibility": eligibility,
        "profile_id": (profile or {}).get("profile_id"),
        "missing_information": sorted(set(missing_information)),
        "warnings": list(dict.fromkeys(global_warnings)),
        "scoring_notes": framework.get("rules_notes") or [],
        "source_reference": framework.get("source_table")
        or "UGC Regulations 2018, Appendix II, Table 2",
    }


def _eligibility(
    profile,
    *,
    total_final,
    research_paper_count,
    groups_with_score,
    combined_cap_applied,
    missing_information,
):
    if not profile:
        return {
            "profile_id": None,
            "status": "advisory",
            "checks": [],
            "notes": ["No eligibility profile was selected."],
        }
    checks = []
    status = "advisory"
    notes = []

    min_score = profile.get("min_research_score")
    min_pubs = profile.get("min_publications")
    min_categories = profile.get("min_categories")

    if min_score is not None:
        passed = total_final >= Decimal(str(min_score))
        checks.append(
            {
                "check": "Minimum research score",
                "required": float(min_score),
                "actual": float(q(total_final)),
                "passed": passed,
                "source": profile.get("source_reference"),
            }
        )
    if min_pubs is not None:
        passed = research_paper_count >= int(min_pubs)
        checks.append(
            {
                "check": "Minimum research publications in peer-reviewed/UGC-listed journals",
                "required": int(min_pubs),
                "actual": research_paper_count,
                "passed": passed,
                "source": profile.get("source_reference"),
            }
        )
    if min_categories is not None:
        passed = len(groups_with_score) >= int(min_categories)
        checks.append(
            {
                "check": "Minimum number of Table 2 categories represented",
                "required": int(min_categories),
                "actual": len(groups_with_score),
                "passed": passed,
                "source": "UGC Regulations 2018, Appendix II, Table 2 notes",
            }
        )
    checks.append(
        {
            "check": "30% combined cap for Policy Document [5(b)] and Invited lectures [6]",
            "required": "Applied",
            "actual": "Applied" if combined_cap_applied else "Not triggered",
            "passed": True,
            "source": "UGC Regulations 2018, Appendix II, Table 2 notes",
        }
    )

    if checks and all(check["passed"] for check in checks):
        status = "eligible"
    elif checks and any(not check["passed"] for check in checks):
        status = "not_eligible"

    if profile.get("verification_status") == "advisory":
        status = "advisory"
        notes.append(
            "This profile is advisory: the regulation does not prescribe a numeric "
            "research-score threshold for it, or the institutional criteria govern."
        )
    if missing_information:
        notes.append(
            "Some approved activities lack verified evidence; they are excluded from "
            "an official calculation until verification is complete."
        )
    return {
        "profile_id": profile.get("profile_id"),
        "label": profile.get("label"),
        "cadre": profile.get("cadre"),
        "status": status,
        "checks": checks,
        "notes": notes,
        "source_reference": profile.get("source_reference"),
    }
