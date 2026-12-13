"""Logical document segment models and default oncology taxonomy seeding."""

from __future__ import annotations

import uuid

from django.db import models
from schemas.canonical import PathologyReviewType


class ClassificationStatus(models.TextChoices):
    AUTO_CLASSIFIED = "AUTO_CLASSIFIED", "Automatically classified"
    MANUAL_CORRECTED = "MANUAL_CORRECTED", "Manually corrected"
    UNCLASSIFIED = "UNCLASSIFIED", "Unclassified"


class DocumentSegment(models.Model):
    """Logical report segment inside a SourceDocument (1..N pages)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        "documents.SourceDocument", on_delete=models.CASCADE, related_name="segments"
    )
    parent_segment = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="amendments"
    )
    start_page = models.PositiveIntegerField(default=1)
    end_page = models.PositiveIntegerField(default=1)
    document_type = models.ForeignKey(
        "documents.DocumentType", on_delete=models.PROTECT, related_name="segments"
    )
    report_date = models.DateField(null=True, blank=True)
    reporting_institution = models.CharField(max_length=255, blank=True, default="")
    is_external_institution = models.BooleanField(default=False)
    pathology_review_type = models.CharField(
        max_length=32,
        choices=[(t.value, t.value) for t in PathologyReviewType],
        default=PathologyReviewType.PRIMARY.value,
    )
    accession_number = models.CharField(max_length=128, blank=True, default="")
    classification_status = models.CharField(
        max_length=32,
        choices=ClassificationStatus.choices,
        default=ClassificationStatus.UNCLASSIFIED,
        db_index=True,
    )
    classification_method = models.CharField(max_length=64, blank=True, default="RULE_BASED")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["start_page", "end_page"]

    def __str__(self) -> str:
        return (
            f"{self.document_id} p.{self.start_page}-{self.end_page} "
            f"[{self.document_type.code}]"
        )
