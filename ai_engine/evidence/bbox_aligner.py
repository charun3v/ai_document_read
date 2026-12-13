"""Deterministic source bounding-box aligner (never trusts LLM-invented coordinates)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from schemas.canonical import EvidenceQuality


@dataclass(frozen=True)
class AlignedEvidence:
    page_number: int
    exact_quote: str
    bbox: dict[str, Any] | None
    evidence_quality: EvidenceQuality


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9\.\-\/%\^]+", text.lower())


def align_quote_to_pages(
    *,
    search_terms: list[str],
    pages_data: list[tuple[int, str, list[dict[str, Any]]]],
) -> AlignedEvidence | None:
    """Locate candidate values/quotes inside real DocumentPage text and word_boxes."""
    cleaned_terms = [t.strip() for t in search_terms if t and t.strip()]
    if not cleaned_terms:
        return None

    for term in cleaned_terms:
        term_tokens = _tokenize(term)
        if not term_tokens:
            continue

        for page_num, page_text, word_boxes in pages_data:
            # 1. Exact contiguous token sequence in word_boxes
            if word_boxes:
                box_tokens = [
                    re.sub(r"^[^\w\.]+|[^\w\.%]+$", "", str(wb.get("text", "")).lower())
                    for wb in word_boxes
                ]
                n = len(term_tokens)
                for i in range(0, max(0, len(box_tokens) - n + 1)):
                    window = box_tokens[i : i + n]
                    if window == term_tokens or all(
                        term_tokens[k] in window[k] for k in range(n)
                    ):
                        matched_boxes = word_boxes[i : i + n]
                        x1 = min(float(b["bbox"][0]) for b in matched_boxes)
                        y1 = min(float(b["bbox"][1]) for b in matched_boxes)
                        x2 = max(float(b["bbox"][2]) for b in matched_boxes)
                        y2 = max(float(b["bbox"][3]) for b in matched_boxes)
                        quote = " ".join(str(b["text"]) for b in matched_boxes)
                        return AlignedEvidence(
                            page_number=page_num,
                            exact_quote=quote,
                            bbox={
                                "x1": round(x1, 1),
                                "y1": round(y1, 1),
                                "x2": round(x2, 1),
                                "y2": round(y2, 1),
                                "coord_space": "0..1000",
                            },
                            evidence_quality=EvidenceQuality.EXACT_SPAN_MATCH,
                        )

            # 2. Page-level substring fallback (without fabricated bbox)
            if term.lower() in page_text.lower():
                idx = page_text.lower().index(term.lower())
                start = max(0, idx - 25)
                end = min(len(page_text), idx + len(term) + 25)
                snippet = page_text[start:end].strip()
                return AlignedEvidence(
                    page_number=page_num,
                    exact_quote=snippet,
                    bbox=None,
                    evidence_quality=EvidenceQuality.PAGE_ONLY,
                )

    return None
