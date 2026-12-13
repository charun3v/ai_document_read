"""REST views for document extractions and patient available extractions."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.shortcuts import get_object_or_404
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.application_registry.authentication import ServicePrincipal
from apps.documents.models import PatientIdentityStatus, SourceDocument
from apps.extraction.models import ExtractedObservation
from apps.patients.models import MasterPatientReference, normalize_uhid

BLOCKING_IDENTITY_STATES = {
    PatientIdentityStatus.CONFLICTING_IDENTIFIERS,
    PatientIdentityStatus.CONFIRMED_MISMATCH,
}


def _serialize_observation(obs: ExtractedObservation, include_evidence: bool) -> dict[str, Any]:
    data: dict[str, Any] = {
        "observation_id": str(obs.id),
        "document_id": str(obs.document_id),
        "segment_id": str(obs.segment_id),
        "schema_code": obs.extraction_run.schema_version.schema_code,
        "schema_version": obs.extraction_run.schema_version.version,
        "concept_code": obs.concept_code,
        "terminology_system": obs.terminology_system,
        "field_path": obs.field_path,
        "entity_group": obs.entity_group,
        "presence_state": obs.presence_state,
        "raw_value": obs.raw_value,
        "normalized_value": obs.normalized_value,
        "data_type": obs.data_type,
        "raw_unit": obs.raw_unit,
        "normalized_unit": obs.normalized_unit,
        "observation_date": obs.observation_date.isoformat() if obs.observation_date else None,
        "reported_reference_range_low": obs.reported_reference_range_low,
        "reported_reference_range_high": obs.reported_reference_range_high,
        "reported_abnormality_flag": obs.reported_abnormality_flag,
        "criticality": obs.criticality,
        "validation_status": obs.validation_status,
        "validation_flags": obs.validation_flags,
        "review_status": obs.review_status,
    }
    if include_evidence:
        data["evidence"] = [
            {
                "page_number": ev.page_number,
                "section_heading": ev.section_heading,
                "exact_quote": ev.exact_quote,
                "bbox": ev.bbox,
                "evidence_quality": ev.evidence_quality,
            }
            for ev in obs.evidence_items.all()
        ]
    return data


class DocumentExtractionsView(APIView):
    """GET /api/v1/documents/{document_id}/extractions/"""

    def get(self, request: Request, document_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        doc = get_object_or_404(
            SourceDocument, id=document_id, application=principal.application
        )
        target_doc = doc.resolve_canonical_document()
        include_evidence = request.query_params.get("include_evidence", "true").lower() != "false"
        obs_qs = (
            ExtractedObservation.objects.filter(document=target_doc)
            .select_related("extraction_run__schema_version")
            .prefetch_related("evidence_items")
        )
        segment_id = request.query_params.get("segment_id")
        if segment_id:
            obs_qs = obs_qs.filter(segment_id=UUID(segment_id))

        id_check = getattr(target_doc, "identity_check", None)
        return Response(
            {
                "document_id": str(doc.id),
                "canonical_document_id": str(target_doc.id),
                "is_duplicate": target_doc.id != doc.id,
                "identity_status": target_doc.identity_status,
                "blocked_for_clinical_population": (
                    target_doc.identity_status in BLOCKING_IDENTITY_STATES
                    and not (id_check and id_check.override_reason)
                ),
                "patient_identity_check": (
                    {
                        "extracted_uhid": id_check.extracted_uhid,
                        "extracted_name": id_check.extracted_name,
                        "extracted_age_years": id_check.extracted_age_years,
                        "extracted_sex": id_check.extracted_sex,
                        "identity_status": id_check.identity_status,
                        "match_details": id_check.match_details,
                    }
                    if id_check
                    else None
                ),
                "observations": [_serialize_observation(o, include_evidence) for o in obs_qs],
            }
        )


class PatientAvailableExtractionsView(APIView):
    """GET /api/v1/patients/{uhid}/available-extractions/"""

    def get(self, request: Request, uhid: str) -> Response:
        norm = normalize_uhid(uhid)
        patient = get_object_or_404(MasterPatientReference, normalized_uhid=norm)

        obs_qs = (
            ExtractedObservation.objects.filter(master_patient=patient)
            .exclude(document__identity_status__in=BLOCKING_IDENTITY_STATES)
            .select_related("extraction_run__schema_version", "segment__document_type", "document")
            .prefetch_related("evidence_items")
        )

        doc_types_param = request.query_params.get("doc_types", "").strip()
        if doc_types_param:
            codes = [c.strip() for c in doc_types_param.split(",") if c.strip()]
            obs_qs = obs_qs.filter(segment__document_type__code__in=codes)

        review_status_param = request.query_params.get("review_status", "").strip()
        if review_status_param:
            obs_qs = obs_qs.filter(review_status=review_status_param)

        return Response(
            {
                "master_patient_id": patient.display_uhid,
                "observations": [_serialize_observation(o, True) for o in obs_qs[:200]],
            }
        )
