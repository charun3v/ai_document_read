"""Unit tests for Phase 5 multi-document boundary segmentation and amendment detection."""

from __future__ import annotations

from ai_engine.segmentation.page_segmenter import segment_document_pages
from ai_engine.validation.duplicate_detector import (
    build_auto_display_title,
    detect_amendment_cues,
)


def test_segment_document_pages_splits_multi_report_pdf() -> None:
    pages = [
        (1, "Complete Blood Count\nHaemoglobin: 10.2 g/dL\nTotal WBC: 5.0\nPlatelets: 200", False),
        (
            2,
            "Renal Function Panel\nCreatinine: 0.7 mg/dL\nUrea: 18\nSodium: 138\nPotassium: 4.1",
            False,
        ),
        (
            3,
            "CT Thorax With Contrast\nFindings: 12 mm nodule\nImpression: Solitary nodule",
            False,
        ),
        (4, "", True),
        (
            5,
            "Histopathology Biopsy Report\nMicroscopic Examination: Wilms tumour\nMargins: Free",
            False,
        ),
    ]
    spans = segment_document_pages(pages)
    assert len(spans) == 4
    assert [(s.start_page, s.end_page, s.doc_type_code) for s in spans] == [
        (1, 1, "LAB_CBC"),
        (2, 2, "LAB_RENAL_BIOCHEM"),
        (3, 4, "IMG_CT_REPORT"),
        (5, 5, "PATH_HISTOPATHOLOGY"),
    ]


def test_detect_amendment_and_auto_display_title() -> None:
    hint = detect_amendment_cues("AMENDED HISTOPATHOLOGY REPORT\nRevised diagnosis: Wilms")
    assert hint.is_amended_or_addendum is True
    assert hint.is_addendum is False

    title = build_auto_display_title(
        doc_type_name="Histopathology",
        is_external=True,
        report_date_str="2026-11-18",
        is_amended=True,
    )
    assert title == "Amended Histopathology — Outside Hospital — 2026-11-18"
