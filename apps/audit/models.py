"""Append-only audit log model for clinical traceability."""

from __future__ import annotations

from django.db import models


class AuditLog(models.Model):
    """Immutable append-only audit trail. Updates and deletes are blocked."""

    id = models.BigAutoField(primary_key=True)
    correlation_id = models.UUIDField(db_index=True)
    actor_type = models.CharField(max_length=32)  # SERVICE, USER, WORKER, SYSTEM
    actor_id = models.CharField(max_length=128)
    actor_role = models.CharField(max_length=32, blank=True, default="")
    application_code = models.CharField(max_length=64, blank=True, default="", db_index=True)
    action = models.CharField(max_length=64, db_index=True)
    target_type = models.CharField(max_length=64)
    target_id = models.CharField(max_length=128, db_index=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["target_type", "target_id", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.action} [{self.target_type}:{self.target_id}]"

    def save(self, *args: object, **kwargs: object) -> None:
        if self.pk is not None:
            raise PermissionError("AuditLog records are append-only and cannot be modified.")
        super().save(*args, **kwargs)  # type: ignore[arg-type]

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        raise PermissionError("AuditLog records are append-only and cannot be deleted.")
