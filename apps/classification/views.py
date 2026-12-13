"""Views for retrieving detected document segments."""

from __future__ import annotations

from uuid import UUID

from django.shortcuts import get_object_or_404
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.application_registry.authentication import ServicePrincipal
from apps.classification.models import DocumentSegment
from apps.documents.models import SourceDocument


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
                "segments": [
                    {
                        "segment_id": str(seg.id),
                        "start_page": seg.start_page,
                        "end_page": seg.end_page,
                        "document_type": seg.document_type.code,
                        "document_type_name": seg.document_type.name,
                        "is_external_institution": seg.is_external_institution,
                        "pathology_review_type": seg.pathology_review_type,
                        "classification_status": seg.classification_status,
                        "classification_method": seg.classification_method,
                    }
                    for seg in segments
                ],
            }
        )
