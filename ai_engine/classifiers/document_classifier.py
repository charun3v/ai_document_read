"""Rule-based and optional LLM fallback document classification."""

from __future__ import annotations

import re
from dataclasses import dataclass

CLASSIFICATION_RULES: dict[str, list[tuple[str, int]]] = {
    "LAB_CBC": [
        (r"\bcomplete blood count\b", 4),
        (r"\bhaemoglobin\b|\bhemoglobin\b|\bhb\b", 2),
        (r"\bplatelet(?:s)?\b", 2),
        (r"\bwbc\b|\btotal leucocyte count\b|\btlc\b", 2),
        (r"\banc\b|\bneutrophil", 2),
        (r"\bmcv\b|\bmchc\b|\bhaematocrit\b|\bhematocrit\b", 2),
    ],
    "LAB_RENAL_BIOCHEM": [
        (r"\brenal function\b|\bliver function\b|\bbiochemistry\b|\bkft\b|\blft\b", 4),
        (r"\bcreatinine\b", 3),
        (r"\burea\b|\bbun\b|\begfr\b", 2),
        (r"\bsodium\b|\bpotassium\b|\bchloride\b", 2),
        (r"\bbilirubin\b|\bast\b|\balt\b|\bsgot\b|\bsgpt\b|\balbumin\b", 2),
    ],
    "PATH_HISTOPATHOLOGY": [
        (r"\bhistopathology\b|\bsurgical pathology\b|\bbiopsy report\b", 5),
        (r"\bmicroscopic examination\b|\bgross examination\b", 4),
        (r"\bperineural invasion\b|\blymphovascular invasion\b", 3),
        (r"\bmargins?\b|\bextranodal extension\b|\bhistological grade\b", 2),
        (r"\bspecimen\b", 1),
    ],
    "IMG_CT_REPORT": [
        (r"\bct\s+(?:thorax|chest|abdomen|pelvis|brain|head|neck|kub|scan)\b", 5),
        (r"\bcomputed tomography\b|\bcect\b|\bncct\b|\bhrct\b", 5),
        (r"\bfindings\b", 2),
        (r"\bimpression\b", 2),
        (r"\bcontrast\b|\bhounsfield\b|\bslice\b", 1),
    ],
}


@dataclass(frozen=True)
class ClassificationResult:
    doc_type_code: str
    score: int
    method: str  # RULE_BASED | UNCLASSIFIED_FALLBACK


def classify_document_text(text: str, *, min_score: int = 5) -> ClassificationResult:
    """Classify document text into an MVP DocumentType code or UNCLASSIFIED."""
    lowered = text.lower()
    if not lowered.strip():
        return ClassificationResult("UNCLASSIFIED", 0, "UNCLASSIFIED_FALLBACK")

    scores: dict[str, int] = {}
    for code, patterns in CLASSIFICATION_RULES.items():
        total = 0
        for pattern, weight in patterns:
            if re.search(pattern, lowered):
                total += weight
        scores[code] = total

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_code, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0

    # Never force ambiguous or weak matches into a known category
    if best_score < min_score or (best_score - second_score) < 2:
        return ClassificationResult("UNCLASSIFIED", best_score, "UNCLASSIFIED_FALLBACK")

    return ClassificationResult(best_code, best_score, "RULE_BASED")
