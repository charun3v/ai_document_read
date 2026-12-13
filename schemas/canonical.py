"""Universal canonical clinical extraction data models (schema-independent of host apps)."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class PresenceState(StrEnum):
    """Explicit clinical presence semantics. Never equate NOT_REPORTED with ABSENT."""

    PRESENT = "PRESENT"
    ABSENT = "ABSENT"
    NOT_REPORTED = "NOT_REPORTED"
    NOT_ASSESSED = "NOT_ASSESSED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    UNKNOWN = "UNKNOWN"
    EQUIVOCAL = "EQUIVOCAL"
    INDETERMINATE = "INDETERMINATE"
    UNABLE_TO_EXTRACT = "UNABLE_TO_EXTRACT"


class ObservationDataType(StrEnum):
    TEXT = "TEXT"
    INTEGER = "INTEGER"
    DECIMAL = "DECIMAL"
    BOOLEAN = "BOOLEAN"
    CATEGORICAL = "CATEGORICAL"
    DATE = "DATE"
    DATE_RANGE = "DATE_RANGE"
    MEASUREMENT = "MEASUREMENT"


class Criticality(StrEnum):
    ROUTINE = "ROUTINE"
    IMPORTANT = "IMPORTANT"
    CRITICAL = "CRITICAL"


class ValidationStatus(StrEnum):
    VALID = "VALID"
    SUSPICIOUS = "SUSPICIOUS"
    INVALID = "INVALID"
    UNSUPPORTED = "UNSUPPORTED"


class ReviewStatus(StrEnum):
    PENDING = "PENDING"
    DRAFT = "DRAFT"
    PARTIALLY_REVIEWED = "PARTIALLY_REVIEWED"
    ESCALATED = "ESCALATED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"


class ExtractionMethod(StrEnum):
    DETERMINISTIC_TEXT = "DETERMINISTIC_TEXT"
    DETERMINISTIC_TABLE = "DETERMINISTIC_TABLE"
    LLM_STRUCTURED = "LLM_STRUCTURED"
    HYBRID_TABLE_LLM = "HYBRID_TABLE_LLM"
    VISION_LANGUAGE = "VISION_LANGUAGE"


class EvidenceQuality(StrEnum):
    EXACT_SPAN_MATCH = "EXACT_SPAN_MATCH"
    FUZZY_SPAN_MATCH = "FUZZY_SPAN_MATCH"
    TABLE_CELL_MATCH = "TABLE_CELL_MATCH"
    PAGE_ONLY = "PAGE_ONLY"
    UNSUPPORTED = "UNSUPPORTED"


class PathologyReviewType(StrEnum):
    PRIMARY = "PRIMARY"
    OUTSIDE_ORIGINAL = "OUTSIDE_ORIGINAL"
    IN_HOUSE_SLIDE_REVIEW = "IN_HOUSE_SLIDE_REVIEW"
    AMENDED = "AMENDED"
    ADDENDUM = "ADDENDUM"


class BoundingBox(BaseModel):
    """Normalized page coordinates in 0..1000 coordinate space."""

    x1: float = Field(ge=0.0, le=1000.0)
    y1: float = Field(ge=0.0, le=1000.0)
    x2: float = Field(ge=0.0, le=1000.0)
    y2: float = Field(ge=0.0, le=1000.0)
    coord_space: str = "0..1000"

    @model_validator(mode="after")
    def validate_bounds(self) -> BoundingBox:
        if self.x2 < self.x1 or self.y2 < self.y1:
            raise ValueError("BoundingBox requires x2 >= x1 and y2 >= y1")
        return self


class FieldEvidence(BaseModel):
    """Source traceability anchored to real OCR/PDF coordinates (never LLM-invented)."""

    page_number: int = Field(ge=1)
    exact_quote: str = Field(min_length=1)
    bbox: BoundingBox | None = None
    section_heading: str | None = None
    table_row: int | None = Field(default=None, ge=0)
    table_col: int | None = Field(default=None, ge=0)
    evidence_quality: EvidenceQuality = EvidenceQuality.EXACT_SPAN_MATCH


class EntityGroup(BaseModel):
    """Groups repeating observations (e.g., lesion #1, specimen A, RT course 2)."""

    entity_type: str
    index: int = Field(ge=0)
    label: str | None = None


class CanonicalObservation(BaseModel):
    """Universal canonical extracted observation independent of destination app field names."""

    observation_id: UUID | None = None
    document_id: UUID
    segment_id: UUID
    schema_code: str
    schema_version: str
    model_identifier: str
    extraction_method: ExtractionMethod

    concept_code: str
    terminology_system: str = "INTERNAL_ONCO"
    field_path: str
    entity_group: EntityGroup | None = None

    presence_state: PresenceState
    raw_value: Any = None
    normalized_value: Any = None
    data_type: ObservationDataType
    raw_unit: str | None = None
    normalized_unit: str | None = None

    observation_date: date | None = None
    patient_age_at_test_days: int | None = Field(default=None, ge=0)
    reported_reference_range_low: float | None = None
    reported_reference_range_high: float | None = None
    reported_abnormality_flag: str | None = None

    criticality: Criticality = Criticality.ROUTINE
    validation_status: ValidationStatus = ValidationStatus.VALID
    validation_flags: list[str] = Field(default_factory=list)
    review_status: ReviewStatus = ReviewStatus.PENDING
    evidence: list[FieldEvidence] = Field(default_factory=list)

    @model_validator(mode="after")
    def enforce_null_and_evidence_rules(self) -> CanonicalObservation:
        if self.presence_state == PresenceState.NOT_REPORTED and self.normalized_value is not None:
            raise ValueError("NOT_REPORTED observations must not carry a non-null normalized_value")
        if (
            self.presence_state == PresenceState.PRESENT
            and self.normalized_value is not None
            and not self.evidence
        ):
            self.validation_status = ValidationStatus.UNSUPPORTED
            if "MISSING_EVIDENCE" not in self.validation_flags:
                self.validation_flags.append("MISSING_EVIDENCE")
        return self
