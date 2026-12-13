"""Patient identity extraction and safety verification (paediatric-aware)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from apps.documents.models import PatientIdentityStatus
from apps.patients.models import normalize_uhid

UHID_RE = re.compile(
    r"(?:UHID|MR\s*No\.?|MRN|Patient\s*ID)\s*[:#\-]?\s*([A-Za-z0-9\-\/]{4,32})",
    re.IGNORECASE,
)
NAME_RE = re.compile(
    r"(?:Patient\s*Name|Name)\s*[:\-]\s*([A-Za-z\s\.\-\/]{2,80}?)(?:\n|$|\s{2,}|UHID|Age|Sex)",
    re.IGNORECASE,
)
AGE_RE = re.compile(
    r"(?:Age(?:/Sex)?)\s*[:\-]\s*(\d+(?:\.\d+)?)\s*(y|yr|yrs|years?|m|mo|months?|d|days?)?",
    re.IGNORECASE,
)
SEX_RE = re.compile(r"(?:Sex|Gender|Age/Sex)\s*[:\-][^A-Za-z\n]*(Male|Female|M|F)\b", re.IGNORECASE)
ACCESSION_RE = re.compile(
    r"(?:Accession\s*No\.?|Lab\s*ID|Report\s*ID)\s*[:#\-]?\s*([A-Za-z0-9\-\/]{3,40})",
    re.IGNORECASE,
)

HONORIFIC_RE = re.compile(r"\b(?:b/o|baby\s+of|baby|master|mst|miss|mr|mrs|ms|shri|smt)\b", re.I)


@dataclass
class IdentityCheckOutcome:
    extracted_uhid: str
    extracted_name: str
    extracted_age_years: float | None
    extracted_sex: str
    extracted_accession: str
    identity_status: str
    match_details: dict[str, Any]


def _normalize_name_tokens(name: str) -> set[str]:
    cleaned = HONORIFIC_RE.sub(" ", name.lower())
    return {tok for tok in re.findall(r"[a-z]+", cleaned) if len(tok) >= 2}


def _normalize_sex(raw_sex: str) -> str:
    s = raw_sex.strip().upper()
    if s in {"M", "MALE"}:
        return "M"
    if s in {"F", "FEMALE"}:
        return "F"
    return ""


def _parse_age_years(val_str: str, unit_str: str | None) -> float | None:
    try:
        val = float(val_str)
    except ValueError:
        return None
    u = (unit_str or "y").lower()
    if u.startswith("d"):
        return round(val / 365.25, 3)
    if u.startswith("m"):
        return round(val / 12.0, 2)
    return val


def verify_patient_identity(
    *,
    document_text: str,
    expected_uhid: str,
    patient_context: dict[str, Any] | None = None,
) -> IdentityCheckOutcome:
    """Extract document header identifiers and compare against selected patient."""
    ctx = patient_context or {}
    uhid_m = UHID_RE.search(document_text)
    name_m = NAME_RE.search(document_text)
    age_m = AGE_RE.search(document_text)
    sex_m = SEX_RE.search(document_text)
    acc_m = ACCESSION_RE.search(document_text)

    ext_uhid = uhid_m.group(1).strip() if uhid_m else ""
    ext_name = name_m.group(1).strip() if name_m else ""
    ext_age = _parse_age_years(age_m.group(1), age_m.group(2)) if age_m else None
    ext_sex = _normalize_sex(sex_m.group(1)) if sex_m else ""
    ext_acc = acc_m.group(1).strip() if acc_m else ""

    exp_norm_uhid = normalize_uhid(expected_uhid)
    ext_norm_uhid = normalize_uhid(ext_uhid) if ext_uhid else ""

    exp_name = str(ctx.get("full_name", "")).strip()
    exp_sex = _normalize_sex(str(ctx.get("sex", "")))
    exp_age = ctx.get("age_years")
    if exp_age is None and ctx.get("dob"):
        try:
            dob = datetime.strptime(str(ctx["dob"]), "%Y-%m-%d").date()
            exp_age = round((date.today() - dob).days / 365.25, 2)
        except ValueError:
            exp_age = None

    details: dict[str, Any] = {"checks": []}

    # 1. Explicit UHID conflict -> immediate CONFIRMED_MISMATCH
    if ext_norm_uhid and ext_norm_uhid != exp_norm_uhid:
        details["checks"].append("UHID_MISMATCH")
        return IdentityCheckOutcome(
            extracted_uhid=ext_uhid,
            extracted_name=ext_name,
            extracted_age_years=ext_age,
            extracted_sex=ext_sex,
            extracted_accession=ext_acc,
            identity_status=PatientIdentityStatus.CONFIRMED_MISMATCH,
            match_details=details,
        )

    uhid_matched = bool(ext_norm_uhid and ext_norm_uhid == exp_norm_uhid)
    if uhid_matched:
        details["checks"].append("UHID_MATCHED")

    # 2. Sex check
    sex_conflict = bool(ext_sex and exp_sex and ext_sex != exp_sex)
    if sex_conflict:
        details["checks"].append("SEX_CONFLICT")

    # 3. Name token overlap (supports initials, ordering, and B/o paediatric prefixes)
    name_overlap = 0.0
    if ext_name and exp_name:
        ext_tokens = _normalize_name_tokens(ext_name)
        exp_tokens = _normalize_name_tokens(exp_name)
        if ext_tokens and exp_tokens:
            denom = max(1, min(len(ext_tokens), len(exp_tokens)))
            name_overlap = len(ext_tokens & exp_tokens) / denom
            details["name_overlap"] = round(name_overlap, 2)

    # 4. Age check (allow wider relative tolerance for young infants, flag > 5y diff)
    age_conflict = False
    if ext_age is not None and exp_age is not None:
        diff = abs(float(ext_age) - float(exp_age))
        if diff > 5.0:
            age_conflict = True
            details["checks"].append("AGE_CONFLICT")

    if sex_conflict or age_conflict:
        return IdentityCheckOutcome(
            extracted_uhid=ext_uhid,
            extracted_name=ext_name,
            extracted_age_years=ext_age,
            extracted_sex=ext_sex,
            extracted_accession=ext_acc,
            identity_status=PatientIdentityStatus.CONFLICTING_IDENTIFIERS,
            match_details=details,
        )

    if uhid_matched and (not exp_name or not ext_name or name_overlap >= 0.5):
        status = PatientIdentityStatus.MATCHED
    elif uhid_matched and name_overlap < 0.5:
        status = PatientIdentityStatus.CONFLICTING_IDENTIFIERS
        details["checks"].append("NAME_CONFLICT_WITH_MATCHING_UHID")
    elif not uhid_matched and exp_name and ext_name and name_overlap >= 0.5:
        status = PatientIdentityStatus.PROBABLE_MATCH
    elif not uhid_matched and exp_name and ext_name and name_overlap == 0.0:
        status = PatientIdentityStatus.CONFIRMED_MISMATCH
        details["checks"].append("NAME_MISMATCH")
    else:
        status = PatientIdentityStatus.INSUFFICIENT_IDENTIFIERS

    return IdentityCheckOutcome(
        extracted_uhid=ext_uhid,
        extracted_name=ext_name,
        extracted_age_years=ext_age,
        extracted_sex=ext_sex,
        extracted_accession=ext_acc,
        identity_status=status,
        match_details=details,
    )
