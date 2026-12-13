"""REST API views for human-in-the-loop review, locks, drafts, overrides, and worklist."""

from __future__ import annotations

from uuid import UUID

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.application_registry.authentication import ServicePrincipal
from apps.classification.models import DocumentSegment
from apps.documents.models import PatientIdentityStatus, SourceDocument
from apps.processing.models import map_user_facing_label
from apps.review.models import ReviewSession
from apps.review.serializers import (
    IdentityOverrideSerializer,
    ReviewDraftSerializer,
    ReviewLockRequestSerializer,
    ReviewSubmitSerializer,
)
from apps.review.services import (
    ReviewLockConflictError,
    acquire_review_lock,
    override_patient_identity,
    save_review_draft,
    submit_review_decisions,
)


class ReviewLockView(APIView):
    """POST /api/v1/reviews/lock/ — Acquire or refresh temporary review lock."""

    def post(self, request: Request) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        serializer = ReviewLockRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        segment = get_object_or_404(
            DocumentSegment, id=data["segment_id"], document__application=principal.application
        )
        try:
            session = acquire_review_lock(
                segment=segment,
                application=principal.application,
                reviewer_id=principal.actor_id,
                reviewer_role=principal.actor_role,
                ttl_minutes=data["ttl_minutes"],
                force_handover=data["force_handover"],
            )
        except ReviewLockConflictError as exc:
            return Response(
                {
                    "error": {
                        "code": "REVIEW_LOCK_CONFLICT",
                        "message": str(exc),
                        "correlation_id": str(getattr(request, "correlation_id", "")),
                        "details": {"holder_id": exc.holder_id, "expires_at": exc.expires_at},
                    }
                },
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            {
                "review_session_id": str(session.id),
                "lock_token": str(session.lock_token),
                "lock_expires_at": session.lock_expires_at.isoformat(),
                "version": session.version,
                "draft_state": session.draft_state,
            },
            status=status.HTTP_200_OK,
        )


class ReviewDraftView(APIView):
    """PATCH /api/v1/reviews/{session_id}/draft/ — Autosave partial review edits."""

    def patch(self, request: Request, session_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        serializer = ReviewDraftSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        session = get_object_or_404(
            ReviewSession, id=session_id, application=principal.application
        )
        try:
            updated = save_review_draft(
                session=session,
                lock_token=data["lock_token"],
                expected_version=data.get("expected_version"),
                draft_state=data["draft_state"],
            )
        except ReviewLockConflictError as exc:
            return Response(
                {
                    "error": {
                        "code": "REVIEW_LOCK_CONFLICT",
                        "message": str(exc),
                        "correlation_id": str(getattr(request, "correlation_id", "")),
                    }
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(
            {
                "review_session_id": str(updated.id),
                "status": updated.status,
                "version": updated.version,
                "lock_expires_at": updated.lock_expires_at.isoformat(),
            }
        )


class ReviewSubmitView(APIView):
    """POST /api/v1/reviews/ — Submit field/section verification decisions."""

    def post(self, request: Request) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        idempotency_key = request.headers.get("Idempotency-Key", "").strip()
        if not idempotency_key:
            raise ValidationError({"Idempotency-Key": "Idempotency-Key header is required."})

        serializer = ReviewSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        segment = get_object_or_404(
            DocumentSegment, id=data["segment_id"], document__application=principal.application
        )
        try:
            result = submit_review_decisions(
                segment=segment,
                application=principal.application,
                reviewer_id=principal.actor_id,
                reviewer_role=principal.actor_role,
                lock_token=data["lock_token"],
                idempotency_key=idempotency_key,
                decisions=data["decisions"],
                correlation_id=getattr(request, "correlation_id", None),
            )
        except ReviewLockConflictError as exc:
            return Response(
                {
                    "error": {
                        "code": "REVIEW_LOCK_CONFLICT",
                        "message": str(exc),
                        "correlation_id": str(getattr(request, "correlation_id", "")),
                    }
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(result, status=status.HTTP_200_OK)


class DocumentIdentityOverrideView(APIView):
    """POST /api/v1/documents/{document_id}/identity-override/"""

    def post(self, request: Request, document_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        serializer = IdentityOverrideSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        doc = get_object_or_404(
            SourceDocument, id=document_id, application=principal.application
        )
        ev = override_patient_identity(
            document=doc,
            reviewer_id=principal.actor_id,
            reviewer_role=principal.actor_role,
            reason=data["reason"],
            resolved_status=data["resolved_status"],
            application_code=principal.app_code,
            correlation_id=getattr(request, "correlation_id", None),
        )
        return Response(
            {
                "override_id": str(ev.id),
                "document_id": str(doc.id),
                "identity_status": doc.identity_status,
            }
        )


class WorklistAPIView(APIView):
    """GET /api/v1/worklist/ — Filterable central review worklist."""

    def get(self, request: Request) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        qs = (
            DocumentSegment.objects.filter(document__application=principal.application)
            .select_related("document", "document__master_patient", "document_type")
            .prefetch_related("document__processing_jobs")
            .order_by("-document__created_at")
        )

        uhid = request.query_params.get("patient_uhid", "").strip()
        if uhid:
            qs = qs.filter(document__master_patient__display_uhid__icontains=uhid)

        doc_type = request.query_params.get("doc_type", "").strip()
        if doc_type:
            qs = qs.filter(document_type__code=doc_type)

        review_status = request.query_params.get("review_status", "").strip()
        if review_status:
            qs = qs.filter(document__review_status=review_status)

        if request.query_params.get("needs_attention") == "true":
            qs = qs.filter(
                Q(
                    document__identity_status__in=[
                        PatientIdentityStatus.CONFLICTING_IDENTIFIERS,
                        PatientIdentityStatus.CONFIRMED_MISMATCH,
                    ]
                )
                | Q(document__review_status="ESCALATED")
            )

        items = []
        for seg in qs[:100]:
            doc = seg.document
            job = doc.processing_jobs.first()
            proc_status = job.status if job else None
            items.append(
                {
                    "segment_id": str(seg.id),
                    "document_id": str(doc.id),
                    "patient_uhid": doc.master_patient.display_uhid,
                    "original_filename": doc.original_filename,
                    "document_type": seg.document_type.code,
                    "document_type_name": seg.document_type.name,
                    "review_status": doc.review_status,
                    "identity_status": doc.identity_status,
                    "user_label": map_user_facing_label(
                        ingest_status=doc.ingest_status,
                        processing_status=proc_status,
                        review_status=doc.review_status,
                        identity_status=doc.identity_status,
                    ),
                    "created_at": doc.created_at.isoformat(),
                }
            )
        return Response({"count": len(items), "results": items})
