"""Business logic for human-in-the-loop verification, locking, drafts, and identity overrides."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from schemas.canonical import Criticality, ReviewStatus

from apps.accounts.roles import can_approve_critical, can_approve_routine
from apps.application_registry.models import RegisteredApplication
from apps.audit.services import record_audit_event
from apps.classification.models import DocumentSegment
from apps.documents.models import DocumentReviewStatus, PatientIdentityStatus, SourceDocument
from apps.evidence.models import PatientIdentityCheck
from apps.extraction.models import ExtractedObservation
from apps.review.models import (
    FieldReviewEvent,
    IdentityOverrideEvent,
    ReviewAction,
    ReviewSession,
    ReviewSessionStatus,
)

BLOCKING_IDENTITY_STATES = {
    PatientIdentityStatus.CONFLICTING_IDENTIFIERS,
    PatientIdentityStatus.CONFIRMED_MISMATCH,
}


class ReviewLockConflictError(Exception):
    """Raised when another active reviewer holds a non-expired lock on the segment."""

    def __init__(self, holder_id: str, expires_at: str) -> None:
        super().__init__(f"Segment is locked for review by {holder_id} until {expires_at}.")
        self.holder_id = holder_id
        self.expires_at = expires_at


def acquire_review_lock(
    *,
    segment: DocumentSegment,
    application: RegisteredApplication,
    reviewer_id: str,
    reviewer_role: str,
    ttl_minutes: int = 15,
    force_handover: bool = False,
) -> ReviewSession:
    """Acquire or refresh a temporary review lock, preventing concurrent conflicting edits."""
    now = timezone.now()
    expires_at = now + timedelta(minutes=ttl_minutes)

    with transaction.atomic():
        # Expire stale locks first
        ReviewSession.objects.filter(
            segment=segment,
            status__in=[ReviewSessionStatus.ACTIVE, ReviewSessionStatus.DRAFT_SAVED],
            lock_expires_at__lte=now,
        ).update(status=ReviewSessionStatus.EXPIRED)

        active = (
            ReviewSession.objects.select_for_update()
            .filter(
                segment=segment,
                status__in=[ReviewSessionStatus.ACTIVE, ReviewSessionStatus.DRAFT_SAVED],
                lock_expires_at__gt=now,
            )
            .first()
        )
        if active is not None:
            if active.reviewer_id == reviewer_id:
                active.lock_expires_at = expires_at
                active.save(update_fields=["lock_expires_at", "updated_at"])
                return active
            if not force_handover:
                raise ReviewLockConflictError(
                    active.reviewer_id, active.lock_expires_at.isoformat()
                )
            active.status = ReviewSessionStatus.RELEASED
            active.save(update_fields=["status", "updated_at"])

        session = ReviewSession.objects.create(
            segment=segment,
            application=application,
            reviewer_id=reviewer_id,
            reviewer_role=reviewer_role,
            lock_token=uuid4(),
            lock_expires_at=expires_at,
            status=ReviewSessionStatus.ACTIVE,
        )

    record_audit_event(
        action="REVIEW_LOCK_ACQUIRED",
        target_type="SourceDocument",
        target_id=segment.document_id,
        actor_type="USER",
        actor_id=reviewer_id,
        actor_role=reviewer_role,
        application_code=application.app_code,
        metadata={"session_id": str(session.id), "handover": force_handover},
    )
    return session


def save_review_draft(
    *,
    session: ReviewSession,
    lock_token: UUID,
    expected_version: int | None,
    draft_state: dict[str, Any],
) -> ReviewSession:
    """Persist partial review edits without approving clinical records."""
    now = timezone.now()
    with transaction.atomic():
        locked = ReviewSession.objects.select_for_update().get(id=session.id)
        if locked.lock_token != lock_token or locked.lock_expires_at <= now:
            raise ReviewLockConflictError(locked.reviewer_id, locked.lock_expires_at.isoformat())
        if expected_version is not None and locked.version != expected_version:
            raise ReviewLockConflictError(locked.reviewer_id, locked.lock_expires_at.isoformat())

        locked.draft_state = draft_state
        locked.status = ReviewSessionStatus.DRAFT_SAVED
        locked.version += 1
        locked.lock_expires_at = now + timedelta(minutes=15)
        locked.save(
            update_fields=["draft_state", "status", "version", "lock_expires_at", "updated_at"]
        )
    return locked


def _validate_reviewer_permissions(
    *, reviewer_role: str, obs: ExtractedObservation, action: str
) -> None:
    if action == ReviewAction.ESCALATE:
        if not can_approve_routine(reviewer_role):
            raise PermissionDenied("Role cannot escalate clinical extractions.")
        return

    if not can_approve_routine(reviewer_role):
        raise PermissionDenied("Role is not permitted to review or approve clinical findings.")

    if (
        obs.criticality == Criticality.CRITICAL.value
        and action in {ReviewAction.ACCEPT, ReviewAction.EDIT}
        and not can_approve_critical(reviewer_role)
    ):
        raise PermissionDenied(
            f"Critical field '{obs.concept_code}' requires Consultant approval."
        )


def submit_review_decisions(
    *,
    segment: DocumentSegment,
    application: RegisteredApplication,
    reviewer_id: str,
    reviewer_role: str,
    lock_token: UUID,
    idempotency_key: str,
    decisions: list[dict[str, Any]],
    correlation_id: UUID | str | None = None,
) -> dict[str, Any]:
    """Apply field/section verification decisions with idempotency, RBAC, and identity gates."""
    if not can_approve_routine(reviewer_role):
        raise PermissionDenied("Your role cannot submit clinical verifications.")

    # Idempotency check (Scenario 11)
    existing_events = list(
        FieldReviewEvent.objects.filter(
            idempotency_key=idempotency_key,
            review_session__application=application,
        ).order_by("created_at")
    )
    if existing_events:
        first_sess = existing_events[0].review_session
        return {
            "idempotent_replay": True,
            "review_session_id": str(first_sess.id),
            "segment_review_status": segment.document.review_status,
            "audit_event_ids": [str(ev.id) for ev in existing_events],
        }

    doc = segment.document
    id_check = getattr(doc, "identity_check", None)
    if doc.identity_status in BLOCKING_IDENTITY_STATES and not (
        id_check and id_check.override_reason
    ):
        raise ValidationError(
            {
                "code": "PATIENT_IDENTITY_BLOCKED",
                "detail": (
                    "Patient identity conflict must be resolved by an authorized consultant "
                    "before clinical approval."
                ),
            }
        )

    now = timezone.now()
    with transaction.atomic():
        session = (
            ReviewSession.objects.select_for_update()
            .filter(segment=segment, lock_token=lock_token)
            .first()
        )
        if session is None or session.lock_expires_at <= now:
            raise ReviewLockConflictError("another reviewer or expired lock", now.isoformat())
        if session.reviewer_id != reviewer_id:
            raise ReviewLockConflictError(session.reviewer_id, session.lock_expires_at.isoformat())

        obs_map = {
            str(o.id): o
            for o in ExtractedObservation.objects.select_for_update().filter(segment=segment)
        }
        created_event_ids: list[str] = []
        any_escalated = False

        for dec in decisions:
            obs_id = str(dec["observation_id"])
            action = str(dec["action"])
            obs = obs_map.get(obs_id)
            if obs is None:
                raise ValidationError({"observation_id": f"Unknown observation {obs_id}."})

            _validate_reviewer_permissions(reviewer_role=reviewer_role, obs=obs, action=action)

            original_val = obs.normalized_value
            corrected_val = dec.get("corrected_value")
            final_val = corrected_val if action == ReviewAction.EDIT else original_val
            reason = str(dec.get("reason", ""))

            ev = FieldReviewEvent.objects.create(
                review_session=session,
                observation=obs,
                action=action,
                original_value=original_val,
                corrected_value=corrected_val if action == ReviewAction.EDIT else None,
                final_value=final_val,
                reviewer_id=reviewer_id,
                reviewer_role=reviewer_role,
                reason=reason,
                idempotency_key=idempotency_key,
            )
            created_event_ids.append(str(ev.id))

            if action == ReviewAction.ACCEPT:
                obs.review_status = ReviewStatus.APPROVED.value
            elif action == ReviewAction.EDIT:
                obs.normalized_value = corrected_val
                obs.review_status = ReviewStatus.APPROVED.value
            elif action == ReviewAction.REJECT:
                obs.review_status = ReviewStatus.REJECTED.value
            elif action == ReviewAction.ESCALATE:
                obs.review_status = ReviewStatus.ESCALATED.value
                any_escalated = True
            elif action == ReviewAction.UNRESOLVED:
                obs.review_status = ReviewStatus.DRAFT.value

            obs.save(update_fields=["normalized_value", "review_status"])

        # Recompute document review_status
        all_statuses = set(
            ExtractedObservation.objects.filter(document=doc).values_list(
                "review_status", flat=True
            )
        )
        if any_escalated or ReviewStatus.ESCALATED.value in all_statuses:
            doc.review_status = DocumentReviewStatus.ESCALATED
            session.status = ReviewSessionStatus.ESCALATED
        elif all_statuses and all_statuses.issubset(
            {ReviewStatus.APPROVED.value, ReviewStatus.REJECTED.value}
        ):
            doc.review_status = DocumentReviewStatus.APPROVED
            session.status = ReviewSessionStatus.COMPLETED
        else:
            doc.review_status = DocumentReviewStatus.PARTIALLY_REVIEWED
            session.status = ReviewSessionStatus.DRAFT_SAVED

        session.version += 1
        session.save(update_fields=["status", "version", "updated_at"])
        doc.save(update_fields=["review_status", "updated_at"])

    record_audit_event(
        action="REVIEW_SUBMITTED",
        target_type="SourceDocument",
        target_id=doc.id,
        actor_type="USER",
        actor_id=reviewer_id,
        actor_role=reviewer_role,
        application_code=application.app_code,
        correlation_id=correlation_id,
        metadata={
            "session_id": str(session.id),
            "events_count": len(created_event_ids),
            "document_review_status": doc.review_status,
        },
    )
    return {
        "idempotent_replay": False,
        "review_session_id": str(session.id),
        "segment_review_status": doc.review_status,
        "audit_event_ids": created_event_ids,
    }


def override_patient_identity(
    *,
    document: SourceDocument,
    reviewer_id: str,
    reviewer_role: str,
    reason: str,
    resolved_status: str = PatientIdentityStatus.MATCHED,
    application_code: str = "",
    correlation_id: UUID | str | None = None,
) -> IdentityOverrideEvent:
    """Allow Consultant-level override of a patient identity conflict with mandatory reason."""
    if not can_approve_critical(reviewer_role):
        raise PermissionDenied("Only a Consultant can override patient identity conflicts.")
    if not reason.strip():
        raise ValidationError({"reason": "A clinical override reason is required."})

    with transaction.atomic():
        previous = document.identity_status
        check, _ = PatientIdentityCheck.objects.get_or_create(document=document)
        check.identity_status = resolved_status
        check.override_by = reviewer_id
        check.override_reason = reason.strip()
        check.override_at = timezone.now()
        check.save(
            update_fields=[
                "identity_status",
                "override_by",
                "override_reason",
                "override_at",
                "checked_at",
            ]
        )
        document.identity_status = resolved_status
        document.save(update_fields=["identity_status", "updated_at"])

        override_ev = IdentityOverrideEvent.objects.create(
            document=document,
            previous_status=previous,
            resolved_status=resolved_status,
            reviewer_id=reviewer_id,
            reviewer_role=reviewer_role,
            reason=reason.strip(),
        )

    record_audit_event(
        action="IDENTITY_OVERRIDE_RECORDED",
        target_type="SourceDocument",
        target_id=document.id,
        actor_type="USER",
        actor_id=reviewer_id,
        actor_role=reviewer_role,
        application_code=application_code,
        correlation_id=correlation_id,
        metadata={"previous_status": previous, "resolved_status": resolved_status},
    )
    return override_ev
