"""Service helpers for recording immutable audit events."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from apps.audit.models import AuditLog


def record_audit_event(
    *,
    action: str,
    target_type: str,
    target_id: str | UUID,
    actor_type: str = "SYSTEM",
    actor_id: str = "system",
    actor_role: str = "",
    application_code: str = "",
    correlation_id: UUID | str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Create an immutable audit log entry without storing raw PHI."""
    corr_uuid = UUID(str(correlation_id)) if correlation_id else uuid4()
    return AuditLog.objects.create(
        correlation_id=corr_uuid,
        actor_type=actor_type,
        actor_id=actor_id,
        actor_role=actor_role,
        application_code=application_code,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        metadata=metadata or {},
    )
