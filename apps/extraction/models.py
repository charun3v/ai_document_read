"""Versioned extraction schemas, model registry, runs, and canonical observations."""

from __future__ import annotations

import uuid

from django.db import models
from schemas.canonical import (
    Criticality,
    ExtractionMethod,
    ObservationDataType,
    PresenceState,
    ReviewStatus,
    ValidationStatus,
)


class SchemaLifecycleState(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    TESTING = "TESTING", "Testing"
    APPROVED = "APPROVED", "Approved"
    ACTIVE = "ACTIVE", "Active"
    DEPRECATED = "DEPRECATED", "Deprecated"
    ARCHIVED = "ARCHIVED", "Archived"


class ExtractionSchemaVersion(models.Model):
    """Version-controlled clinical extraction schema with lifecycle gating."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document_type = models.ForeignKey(
        "documents.DocumentType", on_delete=models.PROTECT, related_name="schema_versions"
    )
    schema_code = models.CharField(max_length=128, db_index=True)
    version = models.CharField(max_length=32)
    lifecycle_state = models.CharField(
        max_length=32,
        choices=SchemaLifecycleState.choices,
        default=SchemaLifecycleState.ACTIVE,
        db_index=True,
    )
    json_schema = models.JSONField(default=dict, blank=True)
    criticality_config = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["schema_code", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["schema_code", "version"],
                name="uniq_schema_code_version",
            )
        ]

    def __str__(self) -> str:
        return f"{self.schema_code}@{self.version} ({self.lifecycle_state})"


class ModelRegistry(models.Model):
    """Configured local inference or deterministic extraction model."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    model_identifier = models.CharField(max_length=128, unique=True)
    provider = models.CharField(max_length=32, default="OLLAMA")  # DETERMINISTIC | OLLAMA | VLLM
    endpoint_url = models.CharField(max_length=255, blank=True, default="")
    timeout_seconds = models.PositiveIntegerField(default=60)
    max_retries = models.PositiveIntegerField(default=2)
    parameters = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["model_identifier"]

    def __str__(self) -> str:
        return f"{self.model_identifier} ({self.provider})"


class ExtractionRun(models.Model):
    """Single execution of a schema + model against a DocumentSegment."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    segment = models.ForeignKey(
        "classification.DocumentSegment",
        on_delete=models.CASCADE,
        related_name="extraction_runs",
    )
    schema_version = models.ForeignKey(
        ExtractionSchemaVersion, on_delete=models.PROTECT, related_name="runs"
    )
    model_registry = models.ForeignKey(
        ModelRegistry, null=True, blank=True, on_delete=models.PROTECT, related_name="runs"
    )
    status = models.CharField(max_length=32, default="COMPLETED", db_index=True)
    raw_output_valid = models.BooleanField(default=True)
    structured_payload = models.JSONField(default=dict, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Run {self.id} [{self.schema_version.schema_code}] ({self.status})"


class ExtractedObservation(models.Model):
    """Canonical extracted clinical observation independent of host app field names."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    extraction_run = models.ForeignKey(
        ExtractionRun, on_delete=models.CASCADE, related_name="observations"
    )
    document = models.ForeignKey(
        "documents.SourceDocument", on_delete=models.CASCADE, related_name="observations"
    )
    segment = models.ForeignKey(
        "classification.DocumentSegment",
        on_delete=models.CASCADE,
        related_name="observations",
    )
    master_patient = models.ForeignKey(
        "patients.MasterPatientReference",
        on_delete=models.PROTECT,
        related_name="observations",
    )

    concept_code = models.CharField(max_length=128, db_index=True)
    terminology_system = models.CharField(max_length=64, default="INTERNAL_ONCO")
    field_path = models.CharField(max_length=255)
    entity_group = models.JSONField(null=True, blank=True)

    presence_state = models.CharField(
        max_length=32,
        choices=[(p.value, p.value) for p in PresenceState],
        default=PresenceState.PRESENT.value,
    )
    raw_value = models.JSONField(null=True, blank=True)
    normalized_value = models.JSONField(null=True, blank=True)
    data_type = models.CharField(
        max_length=32,
        choices=[(d.value, d.value) for d in ObservationDataType],
        default=ObservationDataType.TEXT.value,
    )
    raw_unit = models.CharField(max_length=64, blank=True, default="")
    normalized_unit = models.CharField(max_length=64, blank=True, default="")

    observation_date = models.DateField(null=True, blank=True, db_index=True)
    patient_age_at_test_days = models.PositiveIntegerField(null=True, blank=True)
    reported_reference_range_low = models.FloatField(null=True, blank=True)
    reported_reference_range_high = models.FloatField(null=True, blank=True)
    reported_abnormality_flag = models.CharField(max_length=32, blank=True, default="")

    extraction_method = models.CharField(
        max_length=32,
        choices=[(m.value, m.value) for m in ExtractionMethod],
        default=ExtractionMethod.LLM_STRUCTURED.value,
    )
    criticality = models.CharField(
        max_length=16,
        choices=[(c.value, c.value) for c in Criticality],
        default=Criticality.ROUTINE.value,
    )
    validation_status = models.CharField(
        max_length=32,
        choices=[(v.value, v.value) for v in ValidationStatus],
        default=ValidationStatus.VALID.value,
    )
    validation_flags = models.JSONField(default=list, blank=True)
    review_status = models.CharField(
        max_length=32,
        choices=[(r.value, r.value) for r in ReviewStatus],
        default=ReviewStatus.PENDING.value,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["field_path"]
        indexes = [
            models.Index(
                fields=["master_patient", "concept_code", "review_status", "-observation_date"]
            ),
        ]

    def __str__(self) -> str:
        return f"{self.concept_code}: {self.normalized_value} ({self.presence_state})"
