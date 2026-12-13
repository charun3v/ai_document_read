"""Canonical extraction schema for Molecular Pathology & Genomic reports."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field

from schemas.canonical import PresenceState


class AlterationType(StrEnum):
    MUTATION = "MUTATION"
    FUSION = "FUSION"
    AMPLIFICATION = "AMPLIFICATION"
    DELETION = "DELETION"
    COPY_NUMBER_ALTERATION = "COPY_NUMBER_ALTERATION"
    METHYLATION = "METHYLATION"
    OTHER = "OTHER"


class MolecularAlteration(BaseModel):
    """Single genomic alteration finding without unsupported treatment claims."""

    gene: str
    variant: str | None = None
    alteration_type: AlterationType = AlterationType.OTHER
    presence_state: PresenceState = PresenceState.PRESENT
    variant_interpretation_as_reported: str | None = None
    specimen: str | None = None


class MolecularPathologySchemaV1(BaseModel):
    """Schema pathology.molecular.v1 for NGS, FISH, PCR, and methylation assays."""

    schema_code: str = "pathology.molecular.v1"
    schema_version: str = "1.0.0"
    reporting_institution: str | None = None
    is_external_institution: bool = False
    accession_number: str | None = None
    report_date: date | None = None
    testing_methodology: str | None = None
    alterations: list[MolecularAlteration] = Field(default_factory=list)
    msi_status: str | None = None
    mmr_status: str | None = None
    tmb_mut_per_mb: float | None = Field(default=None, ge=0.0)
    molecular_classification: str | None = None
    comments: str | None = None
