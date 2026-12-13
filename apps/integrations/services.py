"""Services for Populate-from-Documents preview and discrepancy detection."""

from __future__ import annotations

from typing import Any

from django.urls import reverse
from schemas.canonical import PresenceState, ReviewStatus

from apps.application_registry.models import RegisteredApplication
from apps.audit.services import record_audit_event
from apps.documents.models import PatientIdentityStatus, RelationshipType
from apps.evidence.views import sign_page_token
from apps.extraction.models import ExtractedObservation
from apps.integrations.models import IntegrationReceipt
from apps.patients.models import MasterPatientReference, normalize_uhid

BLOCKING_IDENTITY_STATES = {
    PatientIdentityStatus.CONFLICTING_IDENTIFIERS,
    PatientIdentityStatus.CONFIRMED_MISMATCH,
}


def _values_conflict(val_a: Any, val_b: Any) -> bool:
    if val_a is None or val_b is None:
        return False
    str_a = str(val_a).strip().lower()
    str_b = str(val_b).strip().lower()
    if not str_a or not str_b:
        return False
    return str_a != str_b


def generate_population_preview(
    *,
    application: RegisteredApplication,
    master_patient_id: str,
    target_form: str,
    field_mappings: list[dict[str, Any]],
    allowed_doc_types: list[str] | None = None,
    existing_verified_data: dict[str, Any] | None = None,
    current_draft_data: dict[str, Any] | None = None,
    require_approved_only: bool = False,
) -> dict[str, Any]:
    """Generate draft form proposals, conflict flags, and source evidence links."""
    existing_map = existing_verified_data or {}
    draft_map = current_draft_data or {}

    norm_uhid = normalize_uhid(master_patient_id)
    patient = MasterPatientReference.objects.filter(normalized_uhid=norm_uhid).first()
    if patient is None:
        return {
            "master_patient_id": master_patient_id,
            "target_app": application.app_code,
            "target_form": target_form,
            "proposals": [],
            "blocked_reasons": [],
            "message": "No uploaded clinical documents are available for this patient yet.",
        }

    # Detect any blocked identity conflicts for this patient's documents
    blocked_docs = list(
        patient.documents.filter(identity_status__in=BLOCKING_IDENTITY_STATES).values_list(
            "original_filename", "identity_status"
        )
    )
    blocked_reasons = [
        f"{fname}: {istatus} (requires Consultant identity resolution)"
        for fname, istatus in blocked_docs
    ]

    obs_qs = (
        ExtractedObservation.objects.filter(master_patient=patient)
        .exclude(document__identity_status__in=BLOCKING_IDENTITY_STATES)
        .exclude(review_status__in=[ReviewStatus.REJECTED.value, ReviewStatus.SUPERSEDED.value])
        .select_related("document", "segment", "segment__document_type")
        .prefetch_related("evidence_items", "document__outgoing_relationships")
        .order_by("-observation_date", "-created_at")
    )
    if allowed_doc_types:
        obs_qs = obs_qs.filter(segment__document_type__code__in=allowed_doc_types)
    if require_approved_only:
        obs_qs = obs_qs.filter(review_status=ReviewStatus.APPROVED.value)

    observations = list(obs_qs)
    by_concept: dict[str, list[ExtractedObservation]] = {}
    for obs in observations:
        by_concept.setdefault(obs.concept_code, []).append(obs)

    proposals: list[dict[str, Any]] = []
    for mapping in field_mappings:
        target_field = str(mapping["target_field"])
        concept_code = str(mapping["concept_code"])
        if mapping.get("protected"):
            continue

        candidates = by_concept.get(concept_code, [])
        if not candidates:
            continue

        chosen = candidates[0]
        proposed_val = (
            chosen.presence_state
            if chosen.presence_state == PresenceState.NOT_REPORTED.value
            else chosen.normalized_value
        )
        existing_val = existing_map.get(target_field)
        draft_val = draft_map.get(target_field)

        conflict_type = "NONE"
        if _values_conflict(draft_val, proposed_val):
            conflict_type = "DRAFT_CONFLICT"
        elif _values_conflict(existing_val, proposed_val):
            conflict_type = "EXISTING_VALUE_CONFLICT"

        # Detect if source document amends an earlier report
        is_amendment = any(
            rel.relationship_type in {RelationshipType.AMENDS, RelationshipType.ADDENDUM_TO}
            for rel in chosen.document.outgoing_relationships.all()
        )

        ev = chosen.evidence_items.first()
        evidence_ref: dict[str, Any] | None = None
        if ev is not None:
            tok = sign_page_token(
                document_id=chosen.document_id,
                page_number=ev.page_number,
                app_code=application.app_code,
            )
            page_url = reverse(
                "v1-document-evidence-page",
                kwargs={"document_id": chosen.document_id, "page_number": ev.page_number},
            )
            evidence_ref = {
                "document_id": str(chosen.document_id),
                "segment_id": str(chosen.segment_id),
                "filename": chosen.document.original_filename,
                "page_number": ev.page_number,
                "exact_quote": ev.exact_quote,
                "bbox": ev.bbox,
                "page_image_url": f"{page_url}?token={tok}",
                "is_external_institution": chosen.document.is_external_institution,
                "is_amendment": is_amendment,
            }

        proposals.append(
            {
                "observation_id": str(chosen.id),
                "segment_id": str(chosen.segment_id),
                "target_field": target_field,
                "concept_code": concept_code,
                "presence_state": chosen.presence_state,
                "proposed_value": proposed_val,
                "unit": chosen.normalized_unit or chosen.raw_unit,
                "existing_value": existing_val,
                "draft_value": draft_val,
                "conflict_type": conflict_type,
                "requires_individual_confirmation": bool(
                    mapping.get("critical")
                    or chosen.criticality == "CRITICAL"
                    or conflict_type != "NONE"
                    or bool(chosen.validation_flags)
                ),
                "validation_flags": chosen.validation_flags,
                "review_status": chosen.review_status,
                "observation_date": (
                    chosen.observation_date.isoformat() if chosen.observation_date else None
                ),
                "evidence": evidence_ref,
            }
        )

    msg = ""
    if not proposals:
        msg = (
            "Blocked documents have unresolved patient identity conflicts."
            if blocked_reasons
            else "No relevant extracted clinical information is available for this form."
        )

    return {
        "master_patient_id": patient.display_uhid,
        "target_app": application.app_code,
        "target_form": target_form,
        "proposals": proposals,
        "blocked_reasons": blocked_reasons,
        "message": msg,
    }


def record_integration_receipt(
    *,
    application: RegisteredApplication,
    idempotency_key: str,
    master_patient_id: str,
    target_form: str,
    target_model: str,
    local_record_ids: list[str],
    persisted_fields: list[str],
    persisted_at: Any,
    review_session_id: Any = None,
    delivery_status: str = "SAVED",
    correlation_id: Any = None,
) -> tuple[IntegrationReceipt, bool]:
    """Idempotently record host application persistence confirmation."""
    existing = IntegrationReceipt.objects.filter(
        application=application, idempotency_key=idempotency_key
    ).first()
    if existing is not None:
        return existing, True

    patient, _ = MasterPatientReference.objects.get_or_create(
        normalized_uhid=normalize_uhid(master_patient_id),
        defaults={"display_uhid": master_patient_id.strip()},
    )
    receipt = IntegrationReceipt.objects.create(
        idempotency_key=idempotency_key,
        application=application,
        master_patient=patient,
        review_session_id=review_session_id,
        target_form=target_form,
        target_model=target_model,
        local_record_ids=local_record_ids,
        persisted_fields=persisted_fields,
        delivery_status=delivery_status,
        persisted_at=persisted_at,
    )
    record_audit_event(
        action="INTEGRATION_RECEIPT_RECORDED",
        target_type="IntegrationReceipt",
        target_id=receipt.id,
        actor_type="SERVICE",
        actor_id=application.app_code,
        application_code=application.app_code,
        correlation_id=correlation_id,
        metadata={"target_model": target_model, "record_count": len(local_record_ids)},
    )
    return receipt, False
