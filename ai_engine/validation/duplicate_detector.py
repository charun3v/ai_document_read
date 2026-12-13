"""Smart duplicate, rescan, and amended-report relationship detection."""

from __future__ import annotations

import re
from dataclasses import dataclass

AMENDED_RE = re.compile(
    r"\b(?:amended\s+(?:report|histopathology|pathology)|addendum|corrigendum|revised\s+report)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class SmartRelationHint:
    is_amended_or_addendum: bool
    is_addendum: bool


def detect_amendment_cues(text: str) -> SmartRelationHint:
    """Detect whether extracted report text represents an amended report or addendum."""
    is_amend = bool(AMENDED_RE.search(text))
    is_addendum = bool(re.search(r"\baddendum\b", text, re.IGNORECASE))
    return SmartRelationHint(is_amended_or_addendum=is_amend, is_addendum=is_addendum)


def build_auto_display_title(
    *,
    doc_type_name: str,
    is_external: bool,
    report_date_str: str = "",
    is_amended: bool = False,
) -> str:
    """Generate a clean human-readable document title without requiring manual naming."""
    parts = [doc_type_name]
    if is_amended:
        parts[0] = f"Amended {doc_type_name}"
    if is_external:
        parts.append("Outside Hospital")
    if report_date_str:
        parts.append(report_date_str)
    return " — ".join(parts)
