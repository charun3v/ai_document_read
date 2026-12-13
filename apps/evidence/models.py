"""FieldEvidence coordinates and PatientIdentityCheck safety models."""

from __future__ import annotations

import uuid

from django.db import models
from schemas.canonical import EvidenceQuality

from apps.documents.models import PatientIdentityStatus


class FieldEvidence(models.Model):
    """Exact document coordinate anchor for an ExtractedObservation."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    observation = models.ForeignKey(
        "extraction.ExtractedObservation",
        on_delete=models.CASCADE,
        related_name="evidence_items",
    )
    page_number = models.PositiveIntegerField(default=1)
    section_heading = models.CharField(max_length=255, blank=True, default="")
    exact_quote = models.TextField()
    bbox = models.JSONField(null=True, blank=True)
    table_row = models.PositiveIntegerField(null=True, blank=True)
    table_col = models.PositiveIntegerField(null=True, blank=True)
    evidence_quality = models.CharField(
        max_length=32,
        choices=[(q.value, q.value) for q in EvidenceQuality],
        default=EvidenceQuality.EXACT_SPAN_MATCH.value,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["page_number"]
        indexes = [models.Index(fields=["observation", "page_number"])]

    def __str__(self) -> str:
        return f"Evidence p.{self.page_number} ({self.evidence_quality})"


class PatientIdentityCheck(models.Model):
    """Compares identifiers extracted from document against registered patient UHID/context."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.OneToOneField(
        "documents.SourceDocument",
        on_delete=models.CASCADE,
        related_name="identity_check",
    )
    extracted_uhid = models.CharField(max_length=64, blank=True, default="")
    extracted_name = models.CharField(max_length=255, blank=True, default="")
    extracted_dob = models.DateField(null=True, blank=True)
    extracted_age_years = models.FloatField(null=True, blank=True)
    extracted_sex = models.CharField(max_length=16, blank=True, default="")
    extracted_accession = models.CharField(max_length=128, blank=True, default="")

    identity_status = models.CharField(
        max_length=32,
        choices=PatientIdentityStatus.choices,
        default=PatientIdentityStatus.PENDING,
        db_index=True,
    )
    match_details = models.JSONField(default=dict, blank=True)
    override_by = models.CharField(max_length=128, blank=True, default="")
    override_reason = models.TextField(blank=True, default="")
    override_at = models.DateTimeField(null=True, blank=True)
    checked_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"IdentityCheck {self.document_id}: {self.identity_status}"
