"""Canonical extraction schema for Complete Blood Count (CBC) reports."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

from schemas.canonical import PresenceState


class LabResultOrigin(StrEnum):
    REPORTED = "REPORTED"
    CALCULATED = "CALCULATED"


class LabObservationItem(BaseModel):
    """Single laboratory analyte observation with paediatric reference-range support."""

    reported_name: str
    standardized_name: str
    loinc_code: str | None = None
    presence_state: PresenceState = PresenceState.PRESENT
    numeric_value: float | None = None
    qualitative_value: str | None = None
    original_unit: str | None = None
    standardized_value: float | None = None
    standardized_unit: str | None = None
    reference_range_text: str | None = None
    reference_low: float | None = None
    reference_high: float | None = None
    abnormality_flag: str | None = None
    result_origin: LabResultOrigin = LabResultOrigin.REPORTED
    suspicious_flags: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_plausible_cbc_ranges(self) -> LabObservationItem:
        """Flag extreme implausible values (e.g., Hb 85 vs 8.5 g/dL) for human check."""
        val = self.standardized_value if self.standardized_value is not None else self.numeric_value
        unit = (self.standardized_unit or self.original_unit or "").lower().strip()
        if val is not None and self.standardized_name == "haemoglobin":
            if unit in {"g/dl", "gm/dl", "g%"} and (val > 25.0 or val < 1.0):
                if "IMPLAUSIBLE_HB_G_DL" not in self.suspicious_flags:
                    self.suspicious_flags.append("IMPLAUSIBLE_HB_G_DL")
        return self


class CBCSchemaV1(BaseModel):
    """Schema lab.cbc.v1 supporting paediatric and adult CBC panels."""

    schema_code: str = "lab.cbc.v1"
    schema_version: str = "1.0.0"
    reporting_institution: str | None = None
    is_external_institution: bool = False
    accession_number: str | None = None
    specimen_type: str | None = "Whole Blood (EDTA)"
    collection_date: date | None = None
    result_date: date | None = None
    patient_age_reported: str | None = None
    observations: list[LabObservationItem] = Field(default_factory=list)
