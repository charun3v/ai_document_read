"""Multi-document PDF boundary detection across extracted pages."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ai_engine.classifiers.document_classifier import classify_document_text

STRONG_START_PATTERNS = [
    re.compile(r"\b(?:complete blood count|cbc\s+report)\b", re.IGNORECASE),
    re.compile(r"\b(?:renal function|liver function|biochemistry\s+panel)\b", re.IGNORECASE),
    re.compile(r"\b(?:histopathology|surgical pathology|biopsy report)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:immunohistochemistry|ihc\s+report|molecular pathology|ngs\s+panel)\b", re.IGNORECASE
    ),
    re.compile(
        r"\b(?:pet[\-\s]?ct|mri\s+(?:brain|spine|pelvis|abdomen|head|neck)|"
        r"ct\s+(?:thorax|chest|abdomen|pelvis|brain|head|neck)|computed tomography)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:discharge summary|operative note|radiotherapy\s+summary|"
        r"brachytherapy|chemotherapy)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bpage\s+1\s*(?:of|/)\s*\d+\b", re.IGNORECASE),
]

PATIENT_HEADER_RE = re.compile(r"\b(?:uhid|patient\s*name|accession\s*no\.?)\b", re.IGNORECASE)


@dataclass(frozen=True)
class PageSegmentSpan:
    start_page: int
    end_page: int
    doc_type_code: str
    classification_method: str


def _has_strong_report_header(text: str) -> bool:
    if any(p.search(text) for p in STRONG_START_PATTERNS):
        return True
    return len(PATIENT_HEADER_RE.findall(text)) >= 2


def segment_document_pages(pages: list[tuple[int, str, bool]]) -> list[PageSegmentSpan]:
    """Group sequential (page_number, text, is_blank) tuples into logical clinical segments."""
    if not pages:
        return [PageSegmentSpan(1, 1, "UNCLASSIFIED", "UNCLASSIFIED_FALLBACK")]

    # Classify each non-blank page individually first
    page_types: list[tuple[int, str, str, bool]] = []
    for page_num, text, is_blank in sorted(pages, key=lambda x: x[0]):
        if is_blank or not text.strip():
            page_types.append((page_num, "", "BLANK", False))
            continue
        clf = classify_document_text(text)
        has_header = _has_strong_report_header(text)
        page_types.append((page_num, text, clf.doc_type_code, has_header))

    spans: list[PageSegmentSpan] = []
    cur_start: int | None = None
    cur_end: int | None = None
    cur_type: str = "UNCLASSIFIED"
    cur_texts: list[str] = []

    for page_num, text, p_type, has_header in page_types:
        if p_type == "BLANK":
            # Keep blank page absorbed into current segment or skip standalone leading blanks
            if cur_start is not None:
                cur_end = page_num
            continue

        if cur_start is None:
            cur_start = page_num
            cur_end = page_num
            cur_type = p_type
            cur_texts = [text]
            continue

        # Decide whether this page starts a new logical report
        type_changed = (
            p_type != "UNCLASSIFIED" and cur_type != "UNCLASSIFIED" and p_type != cur_type
        )
        explicit_new_same_type = (
            p_type != "UNCLASSIFIED"
            and p_type == cur_type
            and has_header
            and bool(re.search(r"\bpage\s+1\s*(?:of|/)\s*\d+\b", text, re.IGNORECASE))
        )

        if type_changed or explicit_new_same_type:
            final_clf = classify_document_text("\n".join(cur_texts))
            final_code = (
                final_clf.doc_type_code if final_clf.doc_type_code != "UNCLASSIFIED" else cur_type
            )
            spans.append(
                PageSegmentSpan(
                    start_page=cur_start,
                    end_page=cur_end or cur_start,
                    doc_type_code=final_code,
                    classification_method=(
                        "MULTI_DOC_SEGMENTATION"
                        if final_code != "UNCLASSIFIED"
                        else "UNCLASSIFIED_FALLBACK"
                    ),
                )
            )
            cur_start = page_num
            cur_end = page_num
            cur_type = p_type
            cur_texts = [text]
        else:
            cur_end = page_num
            cur_texts.append(text)
            if cur_type == "UNCLASSIFIED" and p_type != "UNCLASSIFIED":
                cur_type = p_type

    if cur_start is not None:
        final_clf = classify_document_text("\n".join(cur_texts))
        final_code = (
            final_clf.doc_type_code if final_clf.doc_type_code != "UNCLASSIFIED" else cur_type
        )
        spans.append(
            PageSegmentSpan(
                start_page=cur_start,
                end_page=cur_end or cur_start,
                doc_type_code=final_code,
                classification_method=(
                    "RULE_BASED"
                    if len(spans) == 0 and final_code != "UNCLASSIFIED"
                    else (
                        "MULTI_DOC_SEGMENTATION"
                        if final_code != "UNCLASSIFIED"
                        else "UNCLASSIFIED_FALLBACK"
                    )
                ),
            )
        )

    return spans or [PageSegmentSpan(1, len(pages), "UNCLASSIFIED", "UNCLASSIFIED_FALLBACK")]
