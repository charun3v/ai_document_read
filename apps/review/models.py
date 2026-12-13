"""Models for review sessions, locking, append-only field review events, and overrides."""

from __future__ import annotations

import uuid

from django.db import models


class ReviewSessionStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    DRAFT_SAVED = "DRAFT_SAVED", "Draft saved"
    COMPLETED = "COMPLETED", "Completed"
    ESCALATED = "ESCALATED", "Escalated"
    RELEASED = "RELEASED", "Released"
    EXPIRED = "EXPIRED", "Expired"


class ReviewAction(models.TextChoices):
    ACCEPT = "ACCEPT", "Accept proposed value"
    EDIT = "EDIT", "Correct proposed value"
    REJECT = "REJECT", "Reject proposed value"
    KEEP_EXISTING = "KEEP_EXISTING", "Retain existing clinical value"
    UNRESOLVED = "UNRESOLVED", "Leave unresolved"
    ESCALATE = "ESCALATE", "Escalate to consultant"


class ReviewSession(models.Model):
    """Tracks temporary reviewer locking, draft autosave, and optimistic concurrency."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    segment = models.ForeignKey(
        "classification.DocumentSegment",
        on_delete=models.CASCADE,
        related_name="review_sessions",
    )
    application = models.ForeignKey(
        "application_registry.RegisteredApplication",
        on_delete=models.PROTECT,
        related_name="review_sessions",
    )
    reviewer_id = models.CharField(max_length=128)
    reviewer_role = models.CharField(max_length=32)
    lock_token = models.UUIDField(default=uuid.uuid4, db_index=True)
    lock_expires_at = models.DateTimeField(db_index=True)
    status = models.CharField(
        max_length=32,
        choices=ReviewSessionStatus.choices,
        default=ReviewSessionStatus.ACTIVE,
        db_index=True,
    )
    draft_state = models.JSONField(default=dict, blank=True)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["segment", "status", "lock_expires_at"]),
        ]

    def __str__(self) -> str:
        return f"ReviewSession {self.id} ({self.reviewer_id}, {self.status})"


class FieldReviewEvent(models.Model):
    """Immutable append-only record of every clinician review decision and correction."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    review_session = models.ForeignKey(
        ReviewSession, on_delete=models.PROTECT, related_name="field_events"
    )
    observation = models.ForeignKey(
        "extraction.ExtractedObservation",
        on_delete=models.PROTECT,
        related_name="review_events",
    )
    action = models.CharField(max_length=32, choices=ReviewAction.choices)
    original_value = models.JSONField(null=True, blank=True)
    corrected_value = models.JSONField(null=True, blank=True)
    final_value = models.JSONField(null=True, blank=True)
    reviewer_id = models.CharField(max_length=128)
    reviewer_role = models.CharField(max_length=32)
    reason = models.TextField(blank=True, default="")
    idempotency_key = models.CharField(max_length=128, blank=True, default="", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.action} on {self.observation_id} by {self.reviewer_id}"

    def save(self, *args: object, **kwargs: object) -> None:
        if not self._state.adding:
            raise PermissionError("FieldReviewEvent records are append-only.")
        super().save(*args, **kwargs)  # type: ignore[arg-type]

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        raise PermissionError("FieldReviewEvent records are append-only.")


class IdentityOverrideEvent(models.Model):
    """Immutable append-only record when an authorized user resolves an identity conflict."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        "documents.SourceDocument",
        on_delete=models.PROTECT,
        related_name="identity_overrides",
    )
    previous_status = models.CharField(max_length=32)
    resolved_status = models.CharField(max_length=32)
    reviewer_id = models.CharField(max_length=128)
    reviewer_role = models.CharField(max_length=32)
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"IdentityOverride {self.document_id} by {self.reviewer_id}"

    def save(self, *args: object, **kwargs: object) -> None:
        if not self._state.adding:
            raise PermissionError("IdentityOverrideEvent records are append-only.")
        super().save(*args, **kwargs)  # type: ignore[arg-type]

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        raise PermissionError("IdentityOverrideEvent records are append-only.")
