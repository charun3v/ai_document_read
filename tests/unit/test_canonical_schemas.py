"""Unit tests for Phase 0 canonical schemas and clinical safety invariants."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError
from schemas.canonical import (
    BoundingBox,
    CanonicalObservation,
    Criticality,
    ExtractionMethod,
    FieldEvidence,
    ObservationDataType,
    PresenceState,
    ValidationStatus,
)
from schemas.imaging.ct_report import CTReportSchemaV1, FindingCertainty
from schemas.laboratory.cbc import CBCSchemaV1, LabObservationItem
from schemas.pathology.histopathology import HistopathologySchemaV1

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic"


def test_not_reported_cannot_have_normalized_value() -> None:
    """Scenario 4 safeguard: NOT_REPORTED must never carry a normalized value."""
    with pytest.raises(ValidationError):
        CanonicalObservation(
            document_id=uuid4(),
            segment_id=uuid4(),
            schema_code="pathology.histopathology.v1",
            schema_version="1.0.0",
            model_identifier="test",
            extraction_method=ExtractionMethod.LLM_STRUCTURED,
            concept_code="ONCO.PATH.PNI",
            field_path="specimens[0].perineural_invasion",
            presence_state=PresenceState.NOT_REPORTED,
            normalized_value="ABSENT",
            data_type=ObservationDataType.CATEGORICAL,
        )


def test_present_observation_without_evidence_marked_unsupported() -> None:
    """Values lacking source document evidence must be flagged UNSUPPORTED."""
    obs = CanonicalObservation(
        document_id=uuid4(),
        segment_id=uuid4(),
        schema_code="lab.cbc.v1",
        schema_version="1.0.0",
        model_identifier="test",
        extraction_method=ExtractionMethod.DETERMINISTIC_TABLE,
        concept_code="LOINC:718-7",
        field_path="observations[0].numeric_value",
        presence_state=PresenceState.PRESENT,
        raw_value="9.8",
        normalized_value=9.8,
        data_type=ObservationDataType.DECIMAL,
        criticality=Criticality.ROUTINE,
        evidence=[],
    )
    assert obs.validation_status == ValidationStatus.UNSUPPORTED
    assert "MISSING_EVIDENCE" in obs.validation_flags


def test_present_observation_with_valid_bbox_remains_valid() -> None:
    obs = CanonicalObservation(
        document_id=uuid4(),
        segment_id=uuid4(),
        schema_code="lab.cbc.v1",
        schema_version="1.0.0",
        model_identifier="test",
        extraction_method=ExtractionMethod.DETERMINISTIC_TABLE,
        concept_code="LOINC:718-7",
        field_path="observations[0].numeric_value",
        presence_state=PresenceState.PRESENT,
        raw_value="9.8",
        normalized_value=9.8,
        data_type=ObservationDataType.DECIMAL,
        evidence=[
            FieldEvidence(
                page_number=1,
                exact_quote="Haemoglobin 9.8 g/dL",
                bbox=BoundingBox(x1=100, y1=200, x2=420, y2=230),
            )
        ],
    )
    assert obs.validation_status == ValidationStatus.VALID


def test_hb_implausible_value_flagged_for_human_review() -> None:
    """Scenario 3 safeguard: Hb extracted as 85 g/dL instead of 8.5 g/dL is flagged."""
    item = LabObservationItem(
        reported_name="Haemoglobin",
        standardized_name="haemoglobin",
        numeric_value=85.0,
        original_unit="g/dL",
        standardized_value=85.0,
        standardized_unit="g/dL",
    )
    assert "IMPLAUSIBLE_HB_G_DL" in item.suspicious_flags


def test_synthetic_cbc_fixture_validates() -> None:
    payload = json.loads(
        (FIXTURES_DIR / "cbc_paediatric_synthetic.json").read_text(encoding="utf-8")
    )
    model = CBCSchemaV1.model_validate(payload)
    assert len(model.observations) == 2
    assert model.observations[0].suspicious_flags == []


def test_synthetic_histopathology_fixture_preserves_not_reported() -> None:
    payload = json.loads(
        (FIXTURES_DIR / "histopathology_synthetic.json").read_text(encoding="utf-8")
    )
    model = HistopathologySchemaV1.model_validate(payload)
    assert model.is_external_institution is True
    assert model.specimens[0].perineural_invasion == PresenceState.NOT_REPORTED


def test_synthetic_ct_fixture_distinguishes_suspected_vs_confirmed() -> None:
    payload = json.loads((FIXTURES_DIR / "ct_report_synthetic.json").read_text(encoding="utf-8"))
    model = CTReportSchemaV1.model_validate(payload)
    assert model.lesions[0].certainty == FindingCertainty.CONFIRMED
    assert model.lesions[1].certainty == FindingCertainty.SUSPECTED
