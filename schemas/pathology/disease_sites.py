"""Disease-site oncology pathology extensions (Breast, H&N, CNS, Paediatric, etc.)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from schemas.canonical import PresenceState
from schemas.pathology.histopathology import HistopathologySchemaV1


class DiseaseSiteProfile(StrEnum):
    GENERAL = "GENERAL"
    PAEDIATRIC = "PAEDIATRIC"
    HEAD_AND_NECK = "HEAD_AND_NECK"
    BREAST = "BREAST"
    CNS = "CNS"
    GASTROINTESTINAL = "GASTROINTESTINAL"
    GYNAECOLOGICAL = "GYNAECOLOGICAL"
    GENITOURINARY = "GENITOURINARY"
    THORACIC = "THORACIC"
    SARCOMA = "SARCOMA"
    HAEMATOLYMPHOID = "HAEMATOLYMPHOID"


class SiteSpecificBiomarkers(BaseModel):
    """Optional disease-specific pathology markers captured alongside core histopathology."""

    er_status: str | None = None
    pr_status: str | None = None
    her2_status: str | None = None
    ki67_percent: float | None = Field(default=None, ge=0.0, le=100.0)
    p16_hpv_status: str | None = None
    idh_status: str | None = None
    atrx_status: str | None = None
    codeletion_1p19q: PresenceState = PresenceState.NOT_REPORTED
    mgmt_methylation: PresenceState = PresenceState.NOT_REPORTED
    n_myc_amplification: PresenceState = PresenceState.NOT_REPORTED
    anaplasia_present: PresenceState = PresenceState.NOT_REPORTED


class DiseaseSiteHistopathologyV2(HistopathologySchemaV1):
    """Extended disease-site pathology schema v2."""

    schema_code: str = "pathology.histopathology.v2"
    schema_version: str = "2.0.0"
    disease_site_profile: DiseaseSiteProfile = DiseaseSiteProfile.GENERAL
    site_biomarkers: SiteSpecificBiomarkers = Field(default_factory=SiteSpecificBiomarkers)
