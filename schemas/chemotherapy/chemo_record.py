"""Canonical extraction schema for Chemotherapy prescriptions and records."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class ChemoDrugAdministration(BaseModel):
    """Single drug entry within a chemotherapy cycle."""

    drug_name: str
    planned_dose: float | None = Field(default=None, ge=0.0)
    delivered_dose: float | None = Field(default=None, ge=0.0)
    dose_unit: str | None = None
    route: str | None = None
    administration_date: date | None = None


class ChemotherapyRecordSchemaV1(BaseModel):
    """Schema treatment.chemotherapy.v1 preserving planned vs delivered dosing."""

    schema_code: str = "treatment.chemotherapy.v1"
    schema_version: str = "1.0.0"
    regimen: str | None = None
    cycle_number: int | None = Field(default=None, ge=1)
    administration_date: date | None = None
    drugs: list[ChemoDrugAdministration] = Field(default_factory=list)
    dose_modifications: str | None = None
    treatment_interruptions: str | None = None
    toxicities: list[str] = Field(default_factory=list)
    discontinuation_reason: str | None = None
    reporting_institution: str | None = None
    is_external_institution: bool = False
