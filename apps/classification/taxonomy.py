"""Seed default hierarchical oncology DocumentType taxonomy."""

from __future__ import annotations

from apps.documents.models import DocumentType

DEFAULT_TAXONOMY: list[tuple[str, str, str, str | None]] = [
    ("LABORATORY", "Laboratory Investigations", "LABORATORY", None),
    ("LAB_CBC", "Complete Blood Count", "LABORATORY", "LABORATORY"),
    ("LAB_RENAL_BIOCHEM", "Renal Function & Biochemistry", "LABORATORY", "LABORATORY"),
    ("PATHOLOGY", "Pathology", "PATHOLOGY", None),
    ("PATH_HISTOPATHOLOGY", "Histopathology", "PATHOLOGY", "PATHOLOGY"),
    ("PATH_IHC", "Immunohistochemistry", "PATHOLOGY", "PATHOLOGY"),
    ("PATH_MOLECULAR", "Molecular Pathology", "PATHOLOGY", "PATHOLOGY"),
    ("IMAGING", "Imaging Reports", "IMAGING", None),
    ("IMG_CT_REPORT", "CT Written Report", "IMAGING", "IMAGING"),
    ("IMG_MRI_REPORT", "MRI Written Report", "IMAGING", "IMAGING"),
    ("IMG_PET_CT_REPORT", "PET-CT Written Report", "IMAGING", "IMAGING"),
    ("TREATMENT", "Treatment Documents", "TREATMENT", None),
    ("TRT_OPERATIVE_NOTE", "Operative Note", "TREATMENT", "TREATMENT"),
    ("TRT_CHEMOTHERAPY", "Chemotherapy Record", "TREATMENT", "TREATMENT"),
    ("TRT_RADIOTHERAPY", "Radiotherapy Summary", "TREATMENT", "TREATMENT"),
    ("TRT_BRACHYTHERAPY", "Brachytherapy Record", "TREATMENT", "TREATMENT"),
    ("CLINICAL", "Clinical Documents", "CLINICAL", None),
    ("CLIN_DISCHARGE_SUMMARY", "Discharge Summary", "CLINICAL", "CLINICAL"),
    ("ADMINISTRATIVE", "Administrative Documents", "ADMINISTRATIVE", None),
    ("UNCLASSIFIED", "Unclassified Document", "UNCLASSIFIED", None),
]


def ensure_default_document_types() -> dict[str, DocumentType]:
    """Idempotently ensure core DocumentType taxonomy rows exist."""
    cache: dict[str, DocumentType] = {}
    for code, name, category, parent_code in DEFAULT_TAXONOMY:
        parent = cache.get(parent_code) if parent_code else None
        obj, _ = DocumentType.objects.get_or_create(
            code=code,
            defaults={"name": name, "category": category, "parent": parent},
        )
        cache[code] = obj
    return cache
