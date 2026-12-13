"""Terminology mapping models preserving original text, version, and licensing metadata."""

from __future__ import annotations

import uuid

from django.db import models


class TerminologySystem(models.TextChoices):
    LOINC = "LOINC", "LOINC"
    UCUM = "UCUM", "UCUM"
    SNOMED_CT = "SNOMED_CT", "SNOMED CT"
    ICD_O = "ICD_O", "ICD-O"
    ICD_10 = "ICD_10", "ICD-10"
    ICD_11 = "ICD_11", "ICD-11"
    INTERNAL_ONCO = "INTERNAL_ONCO", "Internal Oncology"


class TerminologyMapping(models.Model):
    """Maps raw or internal concepts to standardized international terminology systems."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    concept_code = models.CharField(max_length=128, db_index=True)
    source_term = models.CharField(max_length=255)
    terminology_system = models.CharField(max_length=32, choices=TerminologySystem.choices)
    normalized_code = models.CharField(max_length=64)
    normalized_display = models.CharField(max_length=255)
    terminology_version = models.CharField(max_length=32, default="2026")
    mapping_method = models.CharField(max_length=32, default="DETERMINISTIC")
    is_human_confirmed = models.BooleanField(default=False)
    license_reviewed = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["concept_code", "terminology_system", "normalized_code"],
                name="uniq_terminology_mapping",
            )
        ]

    def __str__(self) -> str:
        return f"{self.concept_code} -> {self.terminology_system}:{self.normalized_code}"
