"""Unit tests for Phase 1 preprocessing, PDF validation, and bounding-box extraction."""

from __future__ import annotations

import io

import pytest
from ai_engine.document_parsing.pdf_extractor import extract_pdf_pages
from ai_engine.ocr.fallback import preprocess_image_for_ocr
from ai_engine.preprocessing.validator import (
    DocumentValidationError,
    validate_document_bytes,
)
from PIL import Image

from tests.helpers import build_encrypted_pdf, build_minimal_text_pdf


def test_validate_digital_pdf_and_extract_word_boxes() -> None:
    pdf_bytes = build_minimal_text_pdf(["Patient UHID SYN001", "Haemoglobin 9.8 g/dL"])
    info = validate_document_bytes(pdf_bytes, max_bytes=1024 * 1024)
    assert info.detected_mime == "application/pdf"
    assert info.page_count == 1

    pages = extract_pdf_pages(pdf_bytes)
    assert len(pages) == 1
    page = pages[0]
    assert page.has_embedded_text is True
    assert "Haemoglobin" in page.extracted_text
    assert any(wb["text"] == "Haemoglobin" for wb in page.word_boxes)
    for wb in page.word_boxes:
        x0, y0, x1, y1 = wb["bbox"]
        assert 0.0 <= x0 <= x1 <= 1000.0
        assert 0.0 <= y0 <= y1 <= 1000.0
    assert page.rendered_png_bytes.startswith(b"\x89PNG")


def test_encrypted_pdf_rejected_cleanly() -> None:
    enc_pdf = build_encrypted_pdf(["Confidential"])
    with pytest.raises(DocumentValidationError) as exc_info:
        validate_document_bytes(enc_pdf, max_bytes=1024 * 1024)
    assert exc_info.value.code == "PASSWORD_PROTECTED_PDF"


def test_spoofed_extension_or_executable_rejected() -> None:
    with pytest.raises(DocumentValidationError) as exc_info:
        validate_document_bytes(b"MZ\x90\x00not-really-a-pdf", max_bytes=1024 * 1024)
    assert exc_info.value.code == "UNSUPPORTED_FILE_TYPE"


def test_blank_image_detected_by_preprocessor() -> None:
    buf = io.BytesIO()
    Image.new("RGB", (200, 200), color=(255, 255, 255)).save(buf, format="PNG")
    _, is_blank, _, methods = preprocess_image_for_ocr(buf.getvalue())
    assert is_blank is True
    assert "grayscale" in methods
