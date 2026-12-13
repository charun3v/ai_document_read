"""Canonical extraction schemas for written MRI and PET-CT imaging reports."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from schemas.imaging.ct_report import LesionObservation


class PETLesionObservation(LesionObservation):
    """PET-CT lesion extending CT lesion with metabolic SUVmax and reported response."""

    suv_max: float | None = Field(default=None, ge=0.0)
    metabolic_response: str | None = None


class MRIReportSchemaV1(BaseModel):
    """Schema imaging.mri_report.v1 for written MRI reports."""

    schema_code: str = "imaging.mri_report.v1"
    schema_version: str = "1.0.0"
    modality: str = "MRI"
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


class PETCTReportSchemaV1(BaseModel):
    """Schema imaging.pet_ct_report.v1 for written PET-CT reports."""

    schema_code: str = "imaging.pet_ct_report.v1"
    schema_version: str = "1.0.0"
    modality: str = "PET-CT"
    anatomical_region: str | None = "Whole Body"
    examination_date: date | None = None
    radiotracer: str | None = "18F-FDG"
    comparison_study_date: date | None = None
    clinical_indication: str | None = None
    reporting_institution: str | None = None
    is_external_institution: bool = False
    lesions: list[PETLesionObservation] = Field(default_factory=list)
    lymph_node_findings: str | None = None
    metastatic_findings_summary: str | None = None
    impression: str | None = None
