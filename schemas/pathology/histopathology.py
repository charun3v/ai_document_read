"""Canonical extraction schema for Histopathology reports."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field

from schemas.canonical import PathologyReviewType, PresenceState


class Laterality(StrEnum):
    LEFT = "LEFT"
    RIGHT = "RIGHT"
    BILATERAL = "BILATERAL"
    MIDLINE = "MIDLINE"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_REPORTED = "NOT_REPORTED"


class SpecimenFinding(BaseModel):
    """Structured findings for a single submitted pathology specimen."""

    specimen_label: str
    procedure: str | None = None
    primary_site: str | None = None
    subsite: str | None = None
    laterality: Laterality = Laterality.NOT_REPORTED
    histological_diagnosis: str | None = None
    histological_subtype: str | None = None
    histological_grade: str | None = None
    tumour_dimensions_mm: list[float] = Field(default_factory=list)
    depth_of_invasion_mm: float | None = None
    lymphovascular_invasion: PresenceState = PresenceState.NOT_REPORTED
    perineural_invasion: PresenceState = PresenceState.NOT_REPORTED
    margin_status: str | None = None
    closest_margin: str | None = None
    closest_margin_distance_mm: float | None = None
    lymph_nodes_examined: int | None = Field(default=None, ge=0)
    lymph_nodes_positive: int | None = Field(default=None, ge=0)
    extranodal_extension: PresenceState = PresenceState.NOT_REPORTED
    treatment_response: str | None = None
    reported_ptnm: str | None = None


class HistopathologySchemaV1(BaseModel):
    """Schema pathology.histopathology.v1 supporting multiple specimens & slide reviews."""

    schema_code: str = "pathology.histopathology.v1"
    schema_version: str = "1.0.0"
    reporting_institution: str | None = None
    is_external_institution: bool = False
    pathology_review_type: PathologyReviewType = PathologyReviewType.PRIMARY
    accession_number: str | None = None
    specimen_collection_date: date | None = None
    report_date: date | None = None
    specimens: list[SpecimenFinding] = Field(default_factory=list)
    final_diagnosis_text: str | None = None
    comments: str | None = None
    recommended_further_tests: list[str] = Field(default_factory=list)
