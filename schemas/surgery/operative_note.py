"""Canonical extraction schema for Operative Notes."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from schemas.pathology.histopathology import Laterality


class OperativeNoteSchemaV1(BaseModel):
    """Schema treatment.operative_note.v1 for surgical oncology procedures."""

    schema_code: str = "treatment.operative_note.v1"
    schema_version: str = "1.0.0"
    surgery_date: date | None = None
    procedure_performed: str | None = None
    anatomical_site: str | None = None
    laterality: Laterality = Laterality.NOT_REPORTED
    operative_findings: str | None = None
    extent_of_resection: str | None = None
    residual_disease: str | None = None
    reconstruction: str | None = None
    specimens_submitted: list[str] = Field(default_factory=list)
    intraoperative_complications: str | None = None
    postoperative_diagnosis: str | None = None
    reporting_institution: str | None = None
    is_external_institution: bool = False
