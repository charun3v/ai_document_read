"""Canonical extraction schema for Brachytherapy records."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class BrachytherapyRecordSchemaV1(BaseModel):
    """Schema treatment.brachytherapy.v1 capturing applications, fractions, and dosimetry."""

    schema_code: str = "treatment.brachytherapy.v1"
    schema_version: str = "1.0.0"
    treatment_site: str | None = None
    application_date: date | None = None
    applicator: str | None = None
    technique: str | None = None
    dose_per_fraction_gy: float | None = Field(default=None, ge=0.0)
    total_dose_gy: float | None = Field(default=None, ge=0.0)
    number_of_applications: int | None = Field(default=None, ge=0)
    number_of_fractions: int | None = Field(default=None, ge=0)
    dosimetric_parameters: dict[str, str] = Field(default_factory=dict)
    reporting_institution: str | None = None
    is_external_institution: bool = False
