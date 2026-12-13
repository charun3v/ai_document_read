"""Deterministic table-first and line parser for CBC and Renal/Biochemistry reports."""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime

import pdfplumber
from schemas.canonical import PresenceState
from schemas.laboratory.cbc import CBCSchemaV1, LabObservationItem, LabResultOrigin
from schemas.laboratory.renal_biochem import RenalBiochemSchemaV1

# Canonical analyte aliases -> (standardized_name, loinc_code, target_unit)
ANALYTE_CATALOG: dict[str, tuple[str, str, str]] = {
    "haemoglobin": ("haemoglobin", "718-7", "g/dL"),
    "hemoglobin": ("haemoglobin", "718-7", "g/dL"),
    "hb": ("haemoglobin", "718-7", "g/dL"),
    "total wbc": ("total_wbc", "6690-2", "10^3/uL"),
    "wbc": ("total_wbc", "6690-2", "10^3/uL"),
    "total leucocyte count": ("total_wbc", "6690-2", "10^3/uL"),
    "tlc": ("total_wbc", "6690-2", "10^3/uL"),
    "anc": ("anc", "751-8", "cells/uL"),
    "absolute neutrophil count": ("anc", "751-8", "cells/uL"),
    "alc": ("alc", "731-0", "cells/uL"),
    "absolute lymphocyte count": ("alc", "731-0", "cells/uL"),
    "platelets": ("platelets", "777-3", "10^3/uL"),
    "platelet count": ("platelets", "777-3", "10^3/uL"),
    "rbc": ("rbc_count", "789-8", "10^6/uL"),
    "rbc count": ("rbc_count", "789-8", "10^6/uL"),
    "haematocrit": ("haematocrit", "4544-3", "%"),
    "hematocrit": ("haematocrit", "4544-3", "%"),
    "pcv": ("haematocrit", "4544-3", "%"),
    "mcv": ("mcv", "787-2", "fL"),
    "mch": ("mch", "785-6", "pg"),
    "mchc": ("mchc", "786-4", "g/dL"),
    "creatinine": ("creatinine", "2160-0", "mg/dL"),
    "serum creatinine": ("creatinine", "2160-0", "mg/dL"),
    "urea": ("urea", "3091-6", "mg/dL"),
    "blood urea": ("urea", "3091-6", "mg/dL"),
    "bun": ("bun", "3094-0", "mg/dL"),
    "egfr": ("egfr", "33914-3", "mL/min/1.73m2"),
    "sodium": ("sodium", "2951-2", "mmol/L"),
    "potassium": ("potassium", "2823-3", "mmol/L"),
    "calcium": ("calcium", "17861-6", "mg/dL"),
    "magnesium": ("magnesium", "19123-9", "mg/dL"),
    "phosphate": ("phosphate", "2777-1", "mg/dL"),
    "chloride": ("chloride", "2075-0", "mmol/L"),
    "bilirubin": ("bilirubin_total", "1975-2", "mg/dL"),
    "total bilirubin": ("bilirubin_total", "1975-2", "mg/dL"),
    "ast": ("ast", "1920-8", "U/L"),
    "sgot": ("ast", "1920-8", "U/L"),
    "alt": ("alt", "1742-6", "U/L"),
    "sgpt": ("alt", "1742-6", "U/L"),
    "alp": ("alp", "6768-6", "U/L"),
    "alkaline phosphatase": ("alp", "6768-6", "U/L"),
    "albumin": ("albumin", "1751-7", "g/dL"),
    "total protein": ("total_protein", "2885-2", "g/dL"),
}

LINE_RE = re.compile(
    r"^(?P<name>[A-Za-z][A-Za-z0-9\s\-\/\(\)]{1,45}?)\s*[:\-]?\s+"
    r"(?P<val>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>[A-Za-z%\/\^\d\*\.]{1,20})?"
    r"(?:\s+(?P<flag>LOW|HIGH|NORMAL|L|H|CRIT))?"
    r"(?:\s+\(?(?P<low>\d+(?:\.\d+)?)\s*[-–]\s*(?P<high>\d+(?:\.\d+)?)\)?)?",
    re.IGNORECASE,
)
logger = logging.getLogger(__name__)


@dataclass
class ParsedLabRow:
    item: LabObservationItem
    raw_line: str
    page_number: int


def _convert_unit(
    std_name: str, value: float, raw_unit: str | None, default_unit: str
) -> tuple[float, str]:
    """Apply deterministic validated unit conversions; preserve original values separately."""
    if not raw_unit:
        return value, default_unit
    u = raw_unit.strip().lower().replace("µ", "u")
    if std_name in {"anc", "alc"} and u in {"10^3/ul", "k/ul", "x10^3/ul"}:
        return round(value * 1000.0, 2), "cells/uL"
    if std_name == "creatinine" and u in {"umol/l", "mcmol/l"}:
        return round(value / 88.4, 2), "mg/dL"
    if std_name == "bilirubin_total" and u in {"umol/l", "mcmol/l"}:
        return round(value / 17.1, 2), "mg/dL"
    if std_name == "haemoglobin" and u in {"g/l"}:
        return round(value / 10.0, 2), "g/dL"
    return value, raw_unit.strip()


def _match_analyte(raw_name: str) -> tuple[str, str, str] | None:
    cleaned = re.sub(r"\s*\(.*?\)\s*", "", raw_name).strip().lower()
    if cleaned in ANALYTE_CATALOG:
        return ANALYTE_CATALOG[cleaned]
    for alias, meta in ANALYTE_CATALOG.items():
        if cleaned == alias or cleaned.startswith(f"{alias} "):
            return meta
    return None


def _parse_date_hint(text: str) -> date | None:
    for pattern, fmt in [
        (r"(\d{4}-\d{2}-\d{2})", "%Y-%m-%d"),
        (r"(\d{2}/\d{2}/\d{4})", "%d/%m/%Y"),
        (r"(\d{2}-\d{2}-\d{4})", "%d-%m-%Y"),
    ]:
        m = re.search(pattern, text)
        if m:
            try:
                return datetime.strptime(m.group(1), fmt).date()
            except ValueError:
                continue
    return None


def _build_lab_item(
    raw_name: str,
    val_str: str,
    unit: str | None,
    flag: str | None,
    low_str: str | None,
    high_str: str | None,
) -> LabObservationItem | None:
    meta = _match_analyte(raw_name)
    if meta is None:
        return None
    std_name, loinc_code, default_unit = meta
    try:
        numeric_val = float(val_str)
    except ValueError:
        return None

    std_val, std_unit = _convert_unit(std_name, numeric_val, unit, default_unit)
    origin = (
        LabResultOrigin.CALCULATED
        if "calc" in raw_name.lower() or "calculated" in raw_name.lower()
        else LabResultOrigin.REPORTED
    )
    low = float(low_str) if low_str else None
    high = float(high_str) if high_str else None
    ref_text = f"{low_str} - {high_str}" if low_str and high_str else None

    return LabObservationItem(
        reported_name=raw_name.strip(),
        standardized_name=std_name,
        loinc_code=loinc_code,
        presence_state=PresenceState.PRESENT,
        numeric_value=numeric_val,
        original_unit=(unit or default_unit).strip(),
        standardized_value=std_val,
        standardized_unit=std_unit,
        reference_range_text=ref_text,
        reference_low=low,
        reference_high=high,
        abnormality_flag=flag.upper() if flag else None,
        result_origin=origin,
    )


def parse_lab_report(
    *,
    doc_type_code: str,
    page_texts: list[tuple[int, str]],
    pdf_bytes: bytes | None = None,
) -> tuple[CBCSchemaV1 | RenalBiochemSchemaV1, list[ParsedLabRow]]:
    """Extract structured CBC or Renal/Biochemistry observations using table-first + regex rules."""
    parsed_rows: list[ParsedLabRow] = []
    seen_keys: set[tuple[str, float | None]] = set()

    # 1. Table-first extraction on digital PDFs
    if pdf_bytes:
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                for p_idx, page in enumerate(pdf.pages, start=1):
                    for table in page.extract_tables() or []:
                        for row in table:
                            cells = [str(c or "").strip() for c in row if c is not None]
                            if len(cells) < 2:
                                continue
                            joined = " ".join(cells)
                            m = LINE_RE.match(joined)
                            if m:
                                item = _build_lab_item(
                                    m.group("name"),
                                    m.group("val"),
                                    m.group("unit"),
                                    m.group("flag"),
                                    m.group("low"),
                                    m.group("high"),
                                )
                                if item is not None:
                                    key = (item.standardized_name, item.numeric_value)
                                    if key not in seen_keys:
                                        seen_keys.add(key)
                                        parsed_rows.append(
                                            ParsedLabRow(
                                                item=item, raw_line=joined, page_number=p_idx
                                            )
                                        )
        except Exception as exc:
            logger.debug("pdfplumber table parse fallback triggered: %s", type(exc).__name__)

    # 2. Line-by-line deterministic fallback on extracted page text
    for page_num, text in page_texts:
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            m = LINE_RE.match(line)
            if not m:
                continue
            item = _build_lab_item(
                m.group("name"),
                m.group("val"),
                m.group("unit"),
                m.group("flag"),
                m.group("low"),
                m.group("high"),
            )
            if item and (item.standardized_name, item.numeric_value) not in seen_keys:
                seen_keys.add((item.standardized_name, item.numeric_value))
                parsed_rows.append(ParsedLabRow(item=item, raw_line=line, page_number=page_num))

    combined_text = "\n".join(t for _, t in page_texts)
    result_dt = _parse_date_hint(combined_text)
    observations = [r.item for r in parsed_rows]

    if doc_type_code == "LAB_RENAL_BIOCHEM":
        return RenalBiochemSchemaV1(result_date=result_dt, observations=observations), parsed_rows
    return CBCSchemaV1(result_date=result_dt, observations=observations), parsed_rows
