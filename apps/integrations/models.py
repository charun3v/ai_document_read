"""Append-only integration persistence receipt models."""

from __future__ import annotations

import uuid

from django.db import models


class DeliveryStatus(models.TextChoices):
    SAVED = "SAVED", "Saved in host database"
    CONFLICT = "CONFLICT", "Conflict unresolved"
    DELIVERY_FAILED = "DELIVERY_FAILED", "Delivery failed"


class IntegrationReceipt(models.Model):
    """Immutable confirmation that a host hospital app persisted approved clinical values."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    idempotency_key = models.CharField(max_length=128)
    application = models.ForeignKey(
        "application_registry.RegisteredApplication",
        on_delete=models.PROTECT,
        related_name="integration_receipts",
    )
    master_patient = models.ForeignKey(
        "patients.MasterPatientReference",
        on_delete=models.PROTECT,
        related_name="integration_receipts",
    )
    review_session = models.ForeignKey(
        "review.ReviewSession",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="integration_receipts",
    )
    target_form = models.CharField(max_length=128)
    target_model = models.CharField(max_length=128)
    local_record_ids = models.JSONField(default=list, blank=True)
    persisted_fields = models.JSONField(default=list, blank=True)
    delivery_status = models.CharField(
        max_length=32, choices=DeliveryStatus.choices, default=DeliveryStatus.SAVED
    )
    persisted_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["application", "idempotency_key"],
                name="uniq_integration_receipt_idempotency",
            )
        ]

    def __str__(self) -> str:
        return f"Receipt {self.application.app_code}:{self.target_model} ({self.delivery_status})"

    def save(self, *args: object, **kwargs: object) -> None:
        if not self._state.adding:
            raise PermissionError("IntegrationReceipt records are append-only.")
        super().save(*args, **kwargs)  # type: ignore[arg-type]

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        raise PermissionError("IntegrationReceipt records are append-only.")
