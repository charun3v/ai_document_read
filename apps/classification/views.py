"""Views for retrieving, splitting, merging, and reclassifying document segments."""

from __future__ import annotations

from uuid import UUID

from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.application_registry.authentication import ServicePrincipal
from apps.classification.models import DocumentSegment
from apps.classification.services import merge_segments, reclassify_segment, split_segment
from apps.documents.models import SourceDocument


class SegmentSplitSerializer(serializers.Serializer):  # type: ignore[type-arg]
    segment_id = serializers.UUIDField()
    split_after_page = serializers.IntegerField(min_value=1)
    first_doc_type = serializers.CharField(required=False, allow_blank=True, default="")
    second_doc_type = serializers.CharField(max_length=64)


class SegmentMergeSerializer(serializers.Serializer):  # type: ignore[type-arg]
    segment_ids = serializers.ListField(child=serializers.UUIDField())
    merged_doc_type = serializers.CharField(max_length=64)


class SegmentReclassifySerializer(serializers.Serializer):  # type: ignore[type-arg]
    document_type = serializers.CharField(max_length=64)
    report_date = serializers.DateField(required=False, allow_null=True)
    reporting_institution = serializers.CharField(required=False, allow_blank=True)
    is_external_institution = serializers.BooleanField(required=False)


def _serialize_segment(seg: DocumentSegment) -> dict[str, object]:
    return {
        "segment_id": str(seg.id),
        "start_page": seg.start_page,
        "end_page": seg.end_page,
        "document_type": seg.document_type.code,
        "document_type_name": seg.document_type.name,
        "report_date": seg.report_date.isoformat() if seg.report_date else None,
        "reporting_institution": seg.reporting_institution,
        "is_external_institution": seg.is_external_institution,
        "pathology_review_type": seg.pathology_review_type,
        "classification_status": seg.classification_status,
        "classification_method": seg.classification_method,
    }


class DocumentSegmentsView(APIView):
    """GET /api/v1/documents/{document_id}/segments/"""

    def get(self, request: Request, document_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        doc = get_object_or_404(
            SourceDocument, id=document_id, application=principal.application
        )
        segments = DocumentSegment.objects.filter(document=doc).select_related("document_type")
        return Response(
            {
                "document_id": str(doc.id),
                "auto_display_title": doc.auto_display_title,
                "segments": [_serialize_segment(seg) for seg in segments],
            }
        )


class DocumentSegmentSplitView(APIView):
    """POST /api/v1/documents/{document_id}/segments/split/"""

    def post(self, request: Request, document_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        serializer = SegmentSplitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        seg = get_object_or_404(
            DocumentSegment,
            id=data["segment_id"],
            document_id=document_id,
            document__application=principal.application,
        )
        first, second = split_segment(
            segment=seg,
            split_after_page=data["split_after_page"],
            first_doc_type_code=data.get("first_doc_type") or None,
            second_doc_type_code=data["second_doc_type"],
            actor_id=principal.actor_id,
            actor_role=principal.actor_role,
        )
        return Response(
            {
                "document_id": str(document_id),
                "segments": [_serialize_segment(first), _serialize_segment(second)],
            },
            status=status.HTTP_200_OK,
        )


class DocumentSegmentMergeView(APIView):
    """POST /api/v1/documents/{document_id}/segments/merge/"""

    def post(self, request: Request, document_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        serializer = SegmentMergeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        doc = get_object_or_404(
            SourceDocument, id=document_id, application=principal.application
        )
        merged = merge_segments(
            document=doc,
            segment_ids=data["segment_ids"],
            merged_doc_type_code=data["merged_doc_type"],
            actor_id=principal.actor_id,
            actor_role=principal.actor_role,
        )
        return Response(
            {"document_id": str(document_id), "segment": _serialize_segment(merged)},
            status=status.HTTP_200_OK,
        )


class DocumentSegmentDetailView(APIView):
    """PATCH /api/v1/documents/{document_id}/segments/{segment_id}/"""

    def patch(self, request: Request, document_id: UUID, segment_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        serializer = SegmentReclassifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        seg = get_object_or_404(
            DocumentSegment,
            id=segment_id,
            document_id=document_id,
            document__application=principal.application,
        )
        updated = reclassify_segment(
            segment=seg,
            doc_type_code=data["document_type"],
            report_date=data.get("report_date"),
            reporting_institution=data.get("reporting_institution"),
            is_external_institution=data.get("is_external_institution"),
            actor_id=principal.actor_id,
            actor_role=principal.actor_role,
        )
        return Response(
            {"document_id": str(document_id), "segment": _serialize_segment(updated)}
        )
