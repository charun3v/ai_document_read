"""Rule-based hierarchical oncology document classification."""

from __future__ import annotations

import re
from dataclasses import dataclass

CLASSIFICATION_RULES: dict[str, list[tuple[str, int]]] = {
    "LAB_CBC": [
        (r"\bcomplete blood count\b|\bcbc\s+report\b", 4),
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
    "PATH_IHC": [
        (r"\bimmunohistochemistry\b|\bihc\s+report\b|\bihc\s+panel\b", 6),
        (r"\bantibody clone\b|\bscoring system\b|\ballred\b", 4),
        (r"\bki-?67\b|\bher2\b|\ber/pr\b|\bp16\b|\bpdl1\b|\bcd20\b|\bdesmin\b|\bmyogenin\b", 2),
        (r"\bpositive\b|\bnegative\b|\bequivocal\b", 1),
    ],
    "PATH_MOLECULAR": [
        (r"\bmolecular pathology\b|\bnext generation sequencing\b|\bngs\s+panel\b", 6),
        (r"\bmutation\b|\bfusion\b|\bamplification\b|\bmethylation\b", 3),
        (r"\bmicrosatellite instability\b|\bmsi\b|\btmb\b|\bmismatch repair\b", 3),
        (r"\b1p/19q\b|\bidh1\b|\bmgmt\b|\bn-?myc\b|\bbraf\b|\begfr\b|\balk\b", 2),
    ],
    "IMG_PET_CT_REPORT": [
        (r"\bpet[\-\s]?ct\b|\b18f[\-\s]?fdg\b|\bfdgp?et\b", 7),
        (r"\bsuv\s*max\b|\bhypermetabolic\b|\bmetabolic response\b", 4),
        (r"\bfindings\b", 1),
        (r"\bimpression\b", 1),
    ],
    "IMG_MRI_REPORT": [
        (
            r"\bmri\s+(?:brain|spine|pelvis|abdomen|head|neck|orbit|knee)\b|\bmagnetic resonance\b",
            6,
        ),
        (r"\bt1w?\b|\bt2w?\b|\bflair\b|\bdwi\b|\badc\b|\bgadolinium\b", 3),
        (r"\bfindings\b", 1),
        (r"\bimpression\b", 1),
    ],
    "IMG_CT_REPORT": [
        (r"\b(?<!pet-)ct\s+(?:thorax|chest|abdomen|pelvis|brain|head|neck|kub|scan)\b", 5),
        (r"\bcomputed tomography\b|\bcect\b|\bncct\b|\bhrct\b", 5),
        (r"\bfindings\b", 2),
        (r"\bimpression\b", 2),
        (r"\bcontrast\b|\bhounsfield\b", 1),
    ],
    "TRT_OPERATIVE_NOTE": [
        (r"\boperative note\b|\boperation record\b|\bsurgery summary\b", 6),
        (r"\bprocedure performed\b|\bintraoperative\b|\bresection\b|\breconstruction\b", 3),
        (r"\bpostoperative diagnosis\b|\bresidual disease\b", 3),
    ],
    "TRT_CHEMOTHERAPY": [
        (r"\bchemotherapy\b|\bsystemic therapy\b|\bchemo\s+cycle\b", 6),
        (r"\bregimen\b|\bcycle\s+(?:no\.?|number|#)\b|\bdose modification\b", 3),
        (r"\biv\s+infusion\b|\bvincristine\b|\bdoxorubicin\b|\bcisplatin\b|\bcarboplatin\b", 2),
    ],
    "TRT_BRACHYTHERAPY": [
        (r"\bbrachytherapy\b|\binterstitial\b|\bintracavitary\b", 7),
        (r"\bapplicator\b|\btandem\b|\bovoids?\b|\bhr-?ctv\b|\bd90\b|\bd2cc\b", 4),
        (r"\bhdr\b|\bldr\b|\bir-?192\b", 3),
    ],
    "TRT_RADIOTHERAPY": [
        (r"\bradiotherapy\b|\bebrt\b|\bradiation therapy summary\b", 6),
        (r"\bimrt\b|\bvmat\b|\b3dcrt\b|\bfractions?\b|\bgy\b|\bcgy\b", 3),
        (r"\bplanned dose\b|\bdelivered dose\b|\breirradiation\b|\bconcurrent\b", 3),
    ],
    "CLIN_DISCHARGE_SUMMARY": [
        (r"\bdischarge summary\b", 7),
        (r"\badmission date\b|\bdischarge date\b|\bhospital course\b", 3),
        (r"\bdischarge medications\b|\bfollow[\-\s]?up instructions\b", 3),
    ],
}


@dataclass(frozen=True)
class ClassificationResult:
    doc_type_code: str
    score: int
    method: str  # RULE_BASED | UNCLASSIFIED_FALLBACK


def classify_document_text(text: str, *, min_score: int = 5) -> ClassificationResult:
    """Classify document text into an oncology DocumentType code or UNCLASSIFIED."""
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

    if best_score < min_score or (best_score - second_score) < 2:
        return ClassificationResult("UNCLASSIFIED", best_score, "UNCLASSIFIED_FALLBACK")

    return ClassificationResult(best_code, best_score, "RULE_BASED")
