"""Canonical extraction schema for written CT radiology reports."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field

from schemas.pathology.histopathology import Laterality


class FindingCertainty(StrEnum):
    CONFIRMED = "CONFIRMED"
    SUSPECTED = "SUSPECTED"
    NEGATED = "NEGATED"
    HISTORICAL = "HISTORICAL"
    DIFFERENTIAL = "DIFFERENTIAL"


class LesionObservation(BaseModel):
    """Single lesion described in a written CT report."""

    lesion_identifier: str | None = None
    anatomical_location: str
    subsite: str | None = None
    laterality: Laterality = Laterality.NOT_REPORTED
    dimensions_mm: list[float] = Field(default_factory=list)
    certainty: FindingCertainty = FindingCertainty.CONFIRMED
    invasion_notes: str | None = None
    is_comparison_measurement: bool = False


class CTReportSchemaV1(BaseModel):
    """Schema imaging.ct_report.v1 for written CT reports (never raw pixel interpretation)."""

    schema_code: str = "imaging.ct_report.v1"
    schema_version: str = "1.0.0"
    modality: str = "CT"
    anatomical_region: str | None = None
    examination_date: date | None = None
    contrast_used: bool | None = None
    comparison_study_date: date | None = None
    clinical_indication: str | None = None
    reporting_institution: str | None = None
    is_external_institution: bool = False
    lesions: list[LesionObservation] = Field(default_factory=list)
    lymph_node_findings: str | None = None
    metastatic_findings_summary: str | None = None
    impression: str | None = None
