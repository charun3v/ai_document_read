"""Canonical extraction schema for Clinical Discharge Summaries."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class DischargeSummarySchemaV1(BaseModel):
    """Schema clinical.discharge_summary.v1 for inpatient/treatment discharge summaries."""

    schema_code: str = "clinical.discharge_summary.v1"
    schema_version: str = "1.0.0"
    admission_date: date | None = None
    discharge_date: date | None = None
    primary_diagnosis: str | None = None
    secondary_diagnoses: list[str] = Field(default_factory=list)
    procedures: list[str] = Field(default_factory=list)
    hospital_course: str | None = None
    treatment_administered: str | None = None
    complications: list[str] = Field(default_factory=list)
    discharge_medications: list[str] = Field(default_factory=list)
    follow_up_instructions: str | None = None
    pending_investigations: list[str] = Field(default_factory=list)
    reporting_institution: str | None = None
    is_external_institution: bool = False
