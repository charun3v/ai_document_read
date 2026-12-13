"""Processing models and user-facing label mapping."""

from __future__ import annotations

import uuid

from django.db import models

from apps.documents.models import DocumentReviewStatus, IngestStatus, PatientIdentityStatus


class JobPriority(models.TextChoices):
    URGENT = "URGENT", "Urgent"
    NORMAL = "NORMAL", "Normal"
    BULK = "BULK", "Bulk"


class ProcessingStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    QUEUED = "QUEUED", "Queued"
    PREPROCESSING = "PREPROCESSING", "Preprocessing"
    OCR = "OCR", "OCR"
    CLASSIFYING = "CLASSIFYING", "Classifying"
    EXTRACTING = "EXTRACTING", "Extracting"
    VALIDATING = "VALIDATING", "Validating"
    COMPLETED = "COMPLETED", "Completed"
    FAILED = "FAILED", "Failed"
    CANCELLED = "CANCELLED", "Cancelled"


class ProcessingJob(models.Model):
    """Asynchronous document processing job tracking retries and errors."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        "documents.SourceDocument", on_delete=models.CASCADE, related_name="processing_jobs"
    )
    priority = models.CharField(
        max_length=16, choices=JobPriority.choices, default=JobPriority.NORMAL, db_index=True
    )
    status = models.CharField(
        max_length=32,
        choices=ProcessingStatus.choices,
        default=ProcessingStatus.PENDING,
        db_index=True,
    )
    attempts = models.PositiveIntegerField(default=0)
    max_attempts = models.PositiveIntegerField(default=3)
    celery_task_id = models.CharField(max_length=128, blank=True, default="")
    last_error_code = models.CharField(max_length=64, blank=True, default="")
    last_error_message = models.TextField(blank=True, default="")
    queued_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-queued_at"]

    def __str__(self) -> str:
        return f"Job {self.id} ({self.status})"


class ProcessingAttempt(models.Model):
    """Per-attempt execution telemetry and applied preprocessing methods."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey(ProcessingJob, on_delete=models.CASCADE, related_name="attempt_logs")
    attempt_number = models.PositiveIntegerField()
    status = models.CharField(max_length=32)
    worker_name = models.CharField(max_length=128, blank=True, default="")
    duration_ms = models.PositiveIntegerField(default=0)
    preprocessing_methods = models.JSONField(default=list, blank=True)
    error_detail = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["attempt_number"]

    def __str__(self) -> str:
        return f"Attempt #{self.attempt_number} ({self.status})"


def map_user_facing_label(
    *,
    ingest_status: str,
    processing_status: str | None,
    review_status: str,
    identity_status: str,
) -> str:
    """Map technical internal states strictly to plain clinician-friendly labels."""
    if ingest_status in {IngestStatus.INVALID, IngestStatus.REJECTED}:
        return "Processing failed"
    if review_status == DocumentReviewStatus.APPROVED:
        return "Verified"
    if identity_status in {
        PatientIdentityStatus.CONFLICTING_IDENTIFIERS,
        PatientIdentityStatus.CONFIRMED_MISMATCH,
    }:
        return "Needs attention"
    if review_status == DocumentReviewStatus.ESCALATED:
        return "Needs attention"
    if processing_status == ProcessingStatus.FAILED:
        return "Processing failed"
    if processing_status == ProcessingStatus.COMPLETED:
        return "Ready for review"
    if processing_status in {
        ProcessingStatus.QUEUED,
        ProcessingStatus.PREPROCESSING,
        ProcessingStatus.OCR,
        ProcessingStatus.CLASSIFYING,
        ProcessingStatus.EXTRACTING,
        ProcessingStatus.VALIDATING,
    }:
        return "Processing"
    return "Uploaded"
