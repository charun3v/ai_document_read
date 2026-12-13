"""Authorized evidence retrieval and short-lived page image serving."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.core import signing
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.application_registry.authentication import ServicePrincipal
from apps.documents.models import DocumentPage, SourceDocument
from apps.documents.storage import read_artifact_bytes
from apps.evidence.models import FieldEvidence

EVIDENCE_SIGNING_SALT = "aicdis.evidence.page.v1"
EVIDENCE_TOKEN_MAX_AGE_SECONDS = 300


def sign_page_token(*, document_id: UUID, page_number: int, app_code: str) -> str:
    payload = {
        "doc": str(document_id),
        "page": page_number,
        "app": app_code,
    }
    return signing.dumps(payload, salt=EVIDENCE_SIGNING_SALT)


def verify_page_token(token: str, *, document_id: UUID, page_number: int) -> dict[str, Any]:
    try:
        data: dict[str, Any] = signing.loads(
            token, salt=EVIDENCE_SIGNING_SALT, max_age=EVIDENCE_TOKEN_MAX_AGE_SECONDS
        )
    except signing.SignatureExpired as exc:
        raise AuthenticationFailed("Evidence page token expired.") from exc
    except signing.BadSignature as exc:
        raise AuthenticationFailed("Invalid evidence page token.") from exc

    if data.get("doc") != str(document_id) or int(data.get("page", -1)) != page_number:
        raise AuthenticationFailed("Evidence token does not match requested document/page.")
    return data


class DocumentEvidenceView(APIView):
    """GET /api/v1/documents/{document_id}/evidence/"""

    def get(self, request: Request, document_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        doc = get_object_or_404(
            SourceDocument, id=document_id, application=principal.application
        )
        pages = DocumentPage.objects.filter(document=doc).order_by("page_number")

        ev_qs = FieldEvidence.objects.filter(observation__document=doc).select_related(
            "observation"
        )
        observation_id = request.query_params.get("observation_id")
        if observation_id:
            ev_qs = ev_qs.filter(observation_id=UUID(observation_id))
        page_filter = request.query_params.get("page")
        if page_filter:
            ev_qs = ev_qs.filter(page_number=int(page_filter))

        page_entries = []
        for p in pages:
            token = sign_page_token(
                document_id=doc.id,
                page_number=p.page_number,
                app_code=principal.app_code,
            )
            page_url = reverse(
                "v1-document-evidence-page",
                kwargs={"document_id": doc.id, "page_number": p.page_number},
            )
            page_entries.append(
                {
                    "page_number": p.page_number,
                    "width_px": p.width_px,
                    "height_px": p.height_px,
                    "page_image_url": f"{page_url}?token={token}",
                }
            )

        highlights = [
            {
                "evidence_id": str(ev.id),
                "observation_id": str(ev.observation_id),
                "concept_code": ev.observation.concept_code,
                "page_number": ev.page_number,
                "exact_quote": ev.exact_quote,
                "bbox": ev.bbox,
                "evidence_quality": ev.evidence_quality,
            }
            for ev in ev_qs
        ]
        return Response(
            {
                "document_id": str(doc.id),
                "pages": page_entries,
                "highlights": highlights,
            }
        )


class DocumentEvidencePageImageView(APIView):
    """GET /api/v1/documents/{document_id}/evidence/page/{page_number}/?token=..."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request: Request, document_id: UUID, page_number: int) -> HttpResponse:
        token = request.query_params.get("token", "").strip()
        if not token:
            return Response(
                {"error": {"code": "UNAUTHORIZED", "message": "Missing evidence token."}},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        try:
            verify_page_token(token, document_id=document_id, page_number=page_number)
        except AuthenticationFailed as exc:
            return Response(
                {"error": {"code": "UNAUTHORIZED", "message": str(exc)}},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        page = get_object_or_404(DocumentPage, document_id=document_id, page_number=page_number)
        if not page.page_image_rel_path:
            return Response(
                {"error": {"code": "NOT_FOUND", "message": "Page image not available."}},
                status=status.HTTP_404_NOT_FOUND,
            )
        png_bytes = read_artifact_bytes(page.page_image_rel_path)
        resp = HttpResponse(png_bytes, content_type="image/png")
        resp["Cache-Control"] = "private, max-age=60"
        return resp
