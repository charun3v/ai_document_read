"""Canonical extraction schema for External Beam Radiotherapy (EBRT) summaries."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from schemas.canonical import PresenceState
from schemas.pathology.histopathology import Laterality


class RadiotherapyCourse(BaseModel):
    """Single radiotherapy course or dose-level phase (planned vs delivered kept distinct)."""

    course_label: str | None = None
    treatment_site: str
    laterality: Laterality = Laterality.NOT_REPORTED
    treatment_intent: str | None = None
    technique: str | None = None
    planned_dose_gy: float | None = Field(default=None, ge=0.0)
    delivered_dose_gy: float | None = Field(default=None, ge=0.0)
    dose_per_fraction_gy: float | None = Field(default=None, ge=0.0)
    planned_fractions: int | None = Field(default=None, ge=0)
    delivered_fractions: int | None = Field(default=None, ge=0)
    start_date: date | None = None
    completion_date: date | None = None
    treatment_interruptions: str | None = None
    concurrent_systemic_therapy: str | None = None
    boost_treatment: str | None = None
    prior_irradiation: PresenceState = PresenceState.NOT_REPORTED
    reirradiation_status: PresenceState = PresenceState.NOT_REPORTED


class RadiotherapySummarySchemaV1(BaseModel):
    """Schema treatment.radiotherapy.v1 supporting multiple RT courses and dose levels."""

    schema_code: str = "treatment.radiotherapy.v1"
    schema_version: str = "1.0.0"
    courses: list[RadiotherapyCourse] = Field(default_factory=list)
    reporting_institution: str | None = None
    is_external_institution: bool = False
    comments: str | None = None
