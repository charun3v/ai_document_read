"""Canonical extraction schema for Immunohistochemistry (IHC) reports."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field


class IHCStatus(StrEnum):
    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"
    EQUIVOCAL = "EQUIVOCAL"
    INDETERMINATE = "INDETERMINATE"
    NOT_REPORTED = "NOT_REPORTED"


class IHCMarkerFinding(BaseModel):
    """Individual IHC marker result preserving clone, intensity, and scoring system."""

    marker_name: str
    gene_or_protein: str | None = None
    result_as_reported: str | None = None
    status: IHCStatus = IHCStatus.NOT_REPORTED
    percentage: float | None = Field(default=None, ge=0.0, le=100.0)
    intensity: str | None = None
    scoring_system: str | None = None
    antibody_clone: str | None = None
    testing_methodology: str | None = None
    interpretation: str | None = None
    specimen: str | None = None
    comments: str | None = None


class IHCSchemaV1(BaseModel):
    """Schema pathology.ihc.v1 supporting multiple markers per report."""

    schema_code: str = "pathology.ihc.v1"
    schema_version: str = "1.0.0"
    reporting_institution: str | None = None
    is_external_institution: bool = False
    accession_number: str | None = None
    report_date: date | None = None
    markers: list[IHCMarkerFinding] = Field(default_factory=list)
    final_interpretation: str | None = None
