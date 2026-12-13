"""REST API views for Phase 7 clinical intelligence features."""

from __future__ import annotations

from uuid import UUID

from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.application_registry.authentication import ServicePrincipal
from apps.clinical_intelligence.models import (
    ClinicalSummaryDraft,
    LesionMatchStatus,
    SummaryType,
)
from apps.clinical_intelligence.services import (
    build_lab_trends,
    build_patient_timeline,
    build_serial_imaging_comparison,
    confirm_lesion_match,
    evaluate_completeness_checklist,
    generate_clinical_summary,
    search_patient_documents,
    update_clinical_summary,
)


class ConfirmLesionMatchSerializer(serializers.Serializer):  # type: ignore[type-arg]
    baseline_observation_id = serializers.UUIDField()
    followup_observation_id = serializers.UUIDField()
    lesion_label = serializers.CharField(max_length=128, required=False, default="")
    match_status = serializers.ChoiceField(
        choices=LesionMatchStatus.choices, default=LesionMatchStatus.CONFIRMED
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class SummaryGenerateSerializer(serializers.Serializer):  # type: ignore[type-arg]
    summary_type = serializers.ChoiceField(choices=SummaryType.choices, default=SummaryType.MDT)
    disease_site = serializers.CharField(max_length=64, required=False, default="PAEDIATRIC")


class SummaryUpdateSerializer(serializers.Serializer):  # type: ignore[type-arg]
    edited_text = serializers.CharField()
    finalize = serializers.BooleanField(default=False)


class PatientSearchSerializer(serializers.Serializer):  # type: ignore[type-arg]
    question = serializers.CharField(min_length=3, max_length=500)


class PatientTimelineView(APIView):
    """GET /api/v1/patients/{uhid}/timeline/"""

    def get(self, request: Request, uhid: str) -> Response:
        return Response(build_patient_timeline(uhid))


class PatientLabTrendsView(APIView):
    """GET /api/v1/patients/{uhid}/lab-trends/"""

    def get(self, request: Request, uhid: str) -> Response:
        codes_param = request.query_params.get("concept_codes", "").strip()
        codes = [c.strip() for c in codes_param.split(",") if c.strip()] or None
        return Response(build_lab_trends(uhid, concept_codes=codes))


class PatientSerialImagingView(APIView):
    """GET /api/v1/patients/{uhid}/serial-imaging/"""

    def get(self, request: Request, uhid: str) -> Response:
        return Response(build_serial_imaging_comparison(uhid))


class PatientConfirmLesionMatchView(APIView):
    """POST /api/v1/patients/{uhid}/serial-imaging/confirm-match/"""

    def post(self, request: Request, uhid: str) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        serializer = ConfirmLesionMatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        link = confirm_lesion_match(
            uhid=uhid,
            baseline_observation_id=data["baseline_observation_id"],
            followup_observation_id=data["followup_observation_id"],
            lesion_label=data["lesion_label"],
            match_status=data["match_status"],
            reviewer_id=principal.actor_id,
            reviewer_role=principal.actor_role,
            notes=data["notes"],
        )
        return Response(
            {"link_id": str(link.id), "match_status": link.match_status},
            status=status.HTTP_201_CREATED,
        )


class PatientCompletenessView(APIView):
    """GET /api/v1/patients/{uhid}/completeness/?disease_site=PAEDIATRIC"""

    def get(self, request: Request, uhid: str) -> Response:
        site = request.query_params.get("disease_site", "PAEDIATRIC")
        return Response(evaluate_completeness_checklist(uhid, disease_site=site))


class PatientSummaryView(APIView):
    """POST /api/v1/patients/{uhid}/summaries/"""

    def post(self, request: Request, uhid: str) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        serializer = SummaryGenerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        draft = generate_clinical_summary(
            uhid=uhid,
            summary_type=data["summary_type"],
            actor_id=principal.actor_id,
            disease_site=data["disease_site"],
        )
        return Response(
            {
                "summary_id": str(draft.id),
                "summary_type": draft.summary_type,
                "status": draft.status,
                "generated_text": draft.generated_text,
                "missing_items": draft.missing_items,
                "conflicts": draft.conflicts,
                "latest_investigation_date": (
                    draft.latest_investigation_date.isoformat()
                    if draft.latest_investigation_date
                    else None
                ),
                "citations": draft.source_citations,
            },
            status=status.HTTP_201_CREATED,
        )


class PatientSummaryDetailView(APIView):
    """PATCH /api/v1/summaries/{summary_id}/"""

    def patch(self, request: Request, summary_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        serializer = SummaryUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        summary = get_object_or_404(ClinicalSummaryDraft, id=summary_id)
        updated = update_clinical_summary(
            summary=summary,
            edited_text=data["edited_text"],
            finalize=data["finalize"],
            reviewer_id=principal.actor_id,
            reviewer_role=principal.actor_role,
        )
        return Response(
            {
                "summary_id": str(updated.id),
                "status": updated.status,
                "finalized_by": updated.finalized_by,
                "text": updated.edited_text or updated.generated_text,
            }
        )


class PatientDocumentSearchView(APIView):
    """POST /api/v1/patients/{uhid}/search/"""

    def post(self, request: Request, uhid: str) -> Response:
        serializer = PatientSearchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        res = search_patient_documents(uhid=uhid, question=serializer.validated_data["question"])
        return Response(res)
