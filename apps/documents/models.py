"""Models for document hierarchy, source registration, pages, and relationships."""

from __future__ import annotations

import uuid

from django.db import models


class IngestStatus(models.TextChoices):
    UPLOADED = "UPLOADED", "Uploaded"
    REGISTERED = "REGISTERED", "Registered"
    UNAVAILABLE = "UNAVAILABLE", "Unavailable"
    INVALID = "INVALID", "Invalid"
    REJECTED = "REJECTED", "Rejected"


class DocumentReviewStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    DRAFT = "DRAFT", "Draft"
    PARTIALLY_REVIEWED = "PARTIALLY_REVIEWED", "Partially reviewed"
    ESCALATED = "ESCALATED", "Escalated"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    SUPERSEDED = "SUPERSEDED", "Superseded"


class PatientIdentityStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    MATCHED = "MATCHED", "Matched"
    PROBABLE_MATCH = "PROBABLE_MATCH", "Probable match"
    INSUFFICIENT_IDENTIFIERS = "INSUFFICIENT_IDENTIFIERS", "Insufficient identifiers"
    CONFLICTING_IDENTIFIERS = "CONFLICTING_IDENTIFIERS", "Conflicting identifiers"
    CONFIRMED_MISMATCH = "CONFIRMED_MISMATCH", "Confirmed mismatch"


class StorageMode(models.TextChoices):
    SOURCE_OWNED = "SOURCE_OWNED", "Source application owns original"
    CENTRAL_MANAGED = "CENTRAL_MANAGED", "Central repository owns original"


class DocumentType(models.Model):
    """Extensible hierarchical document classification taxonomy."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=150)
    category = models.CharField(max_length=64, db_index=True)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "code"]

    def __str__(self) -> str:
        return f"{self.category}: {self.name}"


class SourceDocument(models.Model):
    """Registered clinical document metadata and artifact reference."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application = models.ForeignKey(
        "application_registry.RegisteredApplication",
        on_delete=models.PROTECT,
        related_name="documents",
    )
    master_patient = models.ForeignKey(
        "patients.MasterPatientReference",
        on_delete=models.PROTECT,
        related_name="documents",
    )
    source_doc_id = models.CharField(max_length=128)
    idempotency_key = models.CharField(max_length=128, blank=True, default="", db_index=True)
    sha256_hash = models.CharField(max_length=64, db_index=True)
    normalized_text_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)

    original_filename = models.CharField(max_length=255)
    auto_display_title = models.CharField(max_length=255, blank=True, default="")
    mime_type = models.CharField(max_length=128)
    file_size_bytes = models.BigIntegerField(default=0)
    page_count = models.PositiveIntegerField(default=0)

    storage_mode = models.CharField(
        max_length=32, choices=StorageMode.choices, default=StorageMode.SOURCE_OWNED
    )
    artifact_rel_path = models.CharField(max_length=512, blank=True, default="")

    ingest_status = models.CharField(
        max_length=32, choices=IngestStatus.choices, default=IngestStatus.REGISTERED, db_index=True
    )
    review_status = models.CharField(
        max_length=32,
        choices=DocumentReviewStatus.choices,
        default=DocumentReviewStatus.PENDING,
        db_index=True,
    )
    identity_status = models.CharField(
        max_length=32,
        choices=PatientIdentityStatus.choices,
        default=PatientIdentityStatus.PENDING,
        db_index=True,
    )

    is_external_institution = models.BooleanField(default=False)
    uploader_id = models.CharField(max_length=128)
    uploader_role = models.CharField(max_length=32)
    encounter_id = models.CharField(max_length=128, blank=True, default="")
    upload_timestamp = models.DateTimeField()
    patient_context = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["application", "source_doc_id"],
                name="uniq_app_source_doc_id",
            )
        ]
        indexes = [
            models.Index(fields=["master_patient", "-created_at"]),
            models.Index(fields=["master_patient", "sha256_hash"]),
        ]

    def __str__(self) -> str:
        return f"{self.original_filename} ({self.id})"

    def resolve_canonical_document(self) -> SourceDocument:
        """Follow EXACT_DUPLICATE link within the same patient so duplicates reuse results."""
        rel = (
            self.outgoing_relationships.filter(relationship_type=RelationshipType.EXACT_DUPLICATE)
            .select_related("to_document")
            .first()
        )
        if rel and rel.to_document.master_patient_id == self.master_patient_id:
            return rel.to_document
        return self


class RelationshipType(models.TextChoices):
    EXACT_DUPLICATE = "EXACT_DUPLICATE", "Exact duplicate"
    RESCANNED_DUPLICATE = "RESCANNED_DUPLICATE", "Rescanned duplicate"
    AMENDS = "AMENDS", "Amends original report"
    ADDENDUM_TO = "ADDENDUM_TO", "Addendum to original report"


class DocumentRelationship(models.Model):
    """Tracks duplicate, amended, and addendum links between documents."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    from_document = models.ForeignKey(
        SourceDocument, on_delete=models.CASCADE, related_name="outgoing_relationships"
    )
    to_document = models.ForeignKey(
        SourceDocument, on_delete=models.CASCADE, related_name="incoming_relationships"
    )
    relationship_type = models.CharField(max_length=32, choices=RelationshipType.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["from_document", "to_document", "relationship_type"],
                name="uniq_document_relationship",
            )
        ]

    def __str__(self) -> str:
        return f"{self.from_document_id} {self.relationship_type} {self.to_document_id}"


class DocumentPage(models.Model):
    """Per-page preprocessing, OCR output, and word-level bounding boxes."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        SourceDocument, on_delete=models.CASCADE, related_name="pages"
    )
    page_number = models.PositiveIntegerField()
    has_embedded_text = models.BooleanField(default=False)
    ocr_status = models.CharField(max_length=32, default="PENDING")
    ocr_engine = models.CharField(max_length=32, blank=True, default="")
    is_blank = models.BooleanField(default=False)
    quality_score = models.FloatField(default=0.0)
    width_px = models.PositiveIntegerField(default=0)
    height_px = models.PositiveIntegerField(default=0)
    extracted_text = models.TextField(blank=True, default="")
    word_boxes = models.JSONField(default=list, blank=True)
    page_image_rel_path = models.CharField(max_length=512, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["page_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["document", "page_number"],
                name="uniq_document_page_number",
            )
        ]

    def __str__(self) -> str:
        return f"{self.document_id} p.{self.page_number}"
