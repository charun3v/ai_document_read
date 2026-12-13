"""Canonical extraction schema for Renal Function & Basic Biochemistry reports."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from schemas.laboratory.cbc import LabObservationItem


class RenalBiochemSchemaV1(BaseModel):
    """Schema lab.renal_biochem.v1 covering RFT, electrolytes, and LFT."""

    schema_code: str = "lab.renal_biochem.v1"
    schema_version: str = "1.0.0"
    reporting_institution: str | None = None
    is_external_institution: bool = False
    accession_number: str | None = None
    specimen_type: str | None = "Serum"
    collection_date: date | None = None
    result_date: date | None = None
    patient_age_reported: str | None = None
    observations: list[LabObservationItem] = Field(default_factory=list)
