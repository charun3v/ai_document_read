"""Unit tests for Phase 2 classifier, lab parser, bbox aligner, and patient identity."""

from __future__ import annotations

from ai_engine.classifiers.document_classifier import classify_document_text
from ai_engine.evidence.bbox_aligner import align_quote_to_pages
from ai_engine.extractors.lab_table_parser import parse_lab_report
from ai_engine.validation.patient_identity import verify_patient_identity
from apps.documents.models import PatientIdentityStatus
from schemas.laboratory.cbc import LabResultOrigin


def test_classifier_identifies_mvp_types_and_leaves_unknown_unclassified() -> None:
    assert (
        classify_document_text(
            "Complete Blood Count\nHaemoglobin: 10.2 g/dL\nTotal WBC: 5.0\nPlatelets: 200"
        ).doc_type_code
        == "LAB_CBC"
    )
    assert (
        classify_document_text(
            "Renal Function Panel\nCreatinine: 0.7 mg/dL\nUrea: 20\nSodium: 139\nPotassium: 4.0"
        ).doc_type_code
        == "LAB_RENAL_BIOCHEM"
    )
    assert (
        classify_document_text(
            "Histopathology Biopsy Report\nMicroscopic Examination: "
            "Perineural invasion: Not identified\nMargins: Clear"
        ).doc_type_code
        == "PATH_HISTOPATHOLOGY"
    )
    assert (
        classify_document_text(
            "CT Thorax With Contrast\nFindings: 12 mm nodule\nImpression: Normal mediastinum"
        ).doc_type_code
        == "IMG_CT_REPORT"
    )
    assert (
        classify_document_text("Hospital Appointment Slip for Tuesday 10:00 AM").doc_type_code
        == "UNCLASSIFIED"
    )


def test_deterministic_lab_parser_conversions_and_hb_flag() -> None:
    text = (
        "Complete Blood Count\n"
        "Result Date: 2026-11-18\n"
        "Haemoglobin: 85 g/dL HIGH (11.5 - 13.5)\n"
        "ANC: 1.4 10^3/uL LOW\n"
        "eGFR (calculated): 92 mL/min\n"
    )
    model, rows = parse_lab_report(doc_type_code="LAB_CBC", page_texts=[(1, text)])
    by_name = {r.item.standardized_name: r.item for r in rows}
    assert "IMPLAUSIBLE_HB_G_DL" in by_name["haemoglobin"].suspicious_flags
    assert by_name["anc"].standardized_value == 1400.0
    assert by_name["anc"].standardized_unit == "cells/uL"
    assert by_name["egfr"].result_origin == LabResultOrigin.CALCULATED


def test_patient_identity_paediatric_and_mismatch_cases() -> None:
    # Exact UHID + paediatric prefix "Master"
    ok = verify_patient_identity(
        document_text="Patient Name: Master Aarav Sharma\nUHID: RC-2026-001\nAge: 4 y Sex: M",
        expected_uhid="RC2026001",
        patient_context={"full_name": "Aarav Sharma", "age_years": 4, "sex": "M"},
    )
    assert ok.identity_status == PatientIdentityStatus.MATCHED

    # Outside scan without UHID, matching B/o neonatal name + sex
    prob = verify_patient_identity(
        document_text="Patient Name: B/o Sunita Verma\nAge: 10 days Sex: Female",
        expected_uhid="RC2026099",
        patient_context={"full_name": "Sunita Verma", "age_years": 0.1, "sex": "F"},
    )
    assert prob.identity_status == PatientIdentityStatus.PROBABLE_MATCH

    # Scenario 5: Different UHID on report -> CONFIRMED_MISMATCH
    bad = verify_patient_identity(
        document_text="Patient Name: Other Patient\nUHID: RC-9999-888\nSex: M",
        expected_uhid="RC-2026-001",
        patient_context={"full_name": "Aarav Sharma", "sex": "M"},
    )
    assert bad.identity_status == PatientIdentityStatus.CONFIRMED_MISMATCH


def test_bbox_aligner_returns_real_coordinates_and_rejects_fabricated_text() -> None:
    pages = [
        (
            1,
            "Haemoglobin 9.8 g/dL",
            [
                {"text": "Haemoglobin", "bbox": [100.0, 200.0, 220.0, 220.0]},
                {"text": "9.8", "bbox": [230.0, 200.0, 260.0, 220.0]},
                {"text": "g/dL", "bbox": [270.0, 200.0, 310.0, 220.0]},
            ],
        )
    ]
    aligned = align_quote_to_pages(search_terms=["9.8 g/dL"], pages_data=pages)
    assert aligned is not None
    assert aligned.bbox == {
        "x1": 230.0,
        "y1": 200.0,
        "x2": 310.0,
        "y2": 220.0,
        "coord_space": "0..1000",
    }
    assert align_quote_to_pages(search_terms=["Hallucinated Value 999"], pages_data=pages) is None
