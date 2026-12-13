"""Views for document registration and audit history retrieval."""

from __future__ import annotations

import base64
import hashlib
import json
from uuid import UUID

from ai_engine.preprocessing.validator import DocumentValidationError, validate_document_bytes
from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.roles import can_upload_documents
from apps.application_registry.authentication import ServicePrincipal
from apps.audit.models import AuditLog
from apps.audit.services import record_audit_event
from apps.documents.models import (
    DocumentRelationship,
    IngestStatus,
    RelationshipType,
    SourceDocument,
)
from apps.documents.serializers import DocumentRegisterSerializer
from apps.documents.storage import save_artifact_bytes
from apps.patients.models import MasterPatientReference, PatientAppCrosswalk, normalize_uhid
from apps.processing.models import JobPriority, ProcessingJob, map_user_facing_label
from apps.processing.views import dispatch_processing_job


def _build_register_response(
    doc: SourceDocument,
    *,
    is_duplicate: bool,
    duplicate_of_id: UUID | None,
    job: ProcessingJob | None,
) -> dict[str, object]:
    doc.refresh_from_db()
    if job is not None:
        job.refresh_from_db()
    proc_status = job.status if job else None
    return {
        "document_id": str(doc.id),
        "ingest_status": doc.ingest_status,
        "is_duplicate": is_duplicate,
        "duplicate_of_document_id": str(duplicate_of_id) if duplicate_of_id else None,
        "processing_job_id": str(job.id) if job else None,
        "user_label": map_user_facing_label(
            ingest_status=doc.ingest_status,
            processing_status=proc_status,
            review_status=doc.review_status,
            identity_status=doc.identity_status,
        ),
    }


class DocumentRegisterView(APIView):
    """POST /api/v1/documents/register/ — Register and validate an uploaded document."""

    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def post(self, request: Request) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        if not can_upload_documents(principal.actor_role):
            raise PermissionDenied("Your role is not permitted to register clinical documents.")

        idempotency_key = request.headers.get("Idempotency-Key", "").strip()
        if idempotency_key:
            existing = SourceDocument.objects.filter(
                application=principal.application, idempotency_key=idempotency_key
            ).first()
            if existing:
                rel = existing.outgoing_relationships.filter(
                    relationship_type=RelationshipType.EXACT_DUPLICATE
                ).first()
                return Response(
                    _build_register_response(
                        existing,
                        is_duplicate=rel is not None,
                        duplicate_of_id=rel.to_document_id if rel else None,
                        job=existing.processing_jobs.first(),
                    ),
                    status=status.HTTP_200_OK,
                )

        raw_payload = dict(request.data)
        if isinstance(raw_payload.get("patient_context"), str):
            try:
                raw_payload["patient_context"] = json.loads(raw_payload["patient_context"])
            except json.JSONDecodeError as exc:
                raise ValidationError({"patient_context": "Invalid JSON string."}) from exc

        serializer = DocumentRegisterSerializer(data=raw_payload)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # Retrieve bytes from multipart upload or base64 JSON payload
        file_bytes = b""
        uploaded_file = request.FILES.get("file")
        if uploaded_file is not None:
            file_bytes = uploaded_file.read()
        elif data.get("file_base64"):
            try:
                file_bytes = base64.b64decode(data["file_base64"], validate=True)
            except Exception as exc:
                raise ValidationError({"file_base64": "Invalid base64 payload."}) from exc

        if not file_bytes:
            raise ValidationError({"file": "Document file bytes are required."})

        try:
            validated = validate_document_bytes(
                file_bytes,
                max_bytes=settings.AICDIS_MAX_UPLOAD_BYTES,
                max_pdf_pages=settings.AICDIS_MAX_PDF_PAGES,
                expected_sha256=data.get("sha256"),
            )
        except DocumentValidationError as exc:
            raise ValidationError({"code": exc.code, "detail": exc.message}) from exc

        norm_uhid = normalize_uhid(data["master_patient_id"])
        corr_id = getattr(request, "correlation_id", None)

        with transaction.atomic():
            patient, _ = MasterPatientReference.objects.get_or_create(
                normalized_uhid=norm_uhid,
                defaults={"display_uhid": data["master_patient_id"].strip()},
            )
            if data.get("local_patient_id"):
                PatientAppCrosswalk.objects.get_or_create(
                    application=principal.application,
                    local_patient_id=data["local_patient_id"],
                    defaults={"master_patient": patient},
                )

            # Exact SHA-256 duplicate check for the same patient
            existing_dup = (
                SourceDocument.objects.filter(
                    master_patient=patient,
                    sha256_hash=validated.sha256,
                    ingest_status=IngestStatus.REGISTERED,
                )
                .order_by("created_at")
                .first()
            )

            doc = SourceDocument.objects.create(
                application=principal.application,
                master_patient=patient,
                source_doc_id=data["source_doc_id"],
                idempotency_key=idempotency_key,
                sha256_hash=validated.sha256,
                original_filename=data["original_filename"],
                mime_type=validated.detected_mime,
                file_size_bytes=validated.size_bytes,
                page_count=validated.page_count,
                ingest_status=IngestStatus.REGISTERED,
                is_external_institution=data["is_external_institution"],
                uploader_id=data["uploader_id"],
                uploader_role=data["uploader_role"],
                encounter_id=data.get("encounter_id", ""),
                upload_timestamp=data["upload_timestamp"],
                patient_context=data.get("patient_context") or {},
            )

            if existing_dup is not None:
                doc.artifact_rel_path = existing_dup.artifact_rel_path
                doc.normalized_text_hash = existing_dup.normalized_text_hash
                doc.save(update_fields=["artifact_rel_path", "normalized_text_hash"])
                DocumentRelationship.objects.create(
                    from_document=doc,
                    to_document=existing_dup,
                    relationship_type=RelationshipType.EXACT_DUPLICATE,
                )
                record_audit_event(
                    action="DUPLICATE_DOCUMENT_DETECTED",
                    target_type="SourceDocument",
                    target_id=doc.id,
                    actor_type="USER",
                    actor_id=principal.actor_id,
                    actor_role=principal.actor_role,
                    application_code=principal.app_code,
                    correlation_id=corr_id,
                    metadata={"duplicate_of": str(existing_dup.id)},
                )
                return Response(
                    _build_register_response(
                        doc,
                        is_duplicate=True,
                        duplicate_of_id=existing_dup.id,
                        job=None,
                    ),
                    status=status.HTTP_201_CREATED,
                )

            rel_path = save_artifact_bytes(doc.id, f"source_{doc.id}", file_bytes)
            doc.artifact_rel_path = rel_path
            doc.save(update_fields=["artifact_rel_path"])

            record_audit_event(
                action="DOCUMENT_REGISTERED",
                target_type="SourceDocument",
                target_id=doc.id,
                actor_type="USER",
                actor_id=principal.actor_id,
                actor_role=principal.actor_role,
                application_code=principal.app_code,
                correlation_id=corr_id,
                metadata={
                    "mime_type": validated.detected_mime,
                    "page_count": validated.page_count,
                    "sha256_prefix": hashlib.sha256(validated.sha256.encode()).hexdigest()[:12],
                },
            )

        job: ProcessingJob | None = None
        mode = data.get("processing_mode", "AUTO")
        if mode in {"AUTO", "URGENT"}:
            priority = JobPriority.URGENT if mode == "URGENT" else JobPriority.NORMAL
            job = dispatch_processing_job(doc, priority=priority)

        return Response(
            _build_register_response(doc, is_duplicate=False, duplicate_of_id=None, job=job),
            status=status.HTTP_201_CREATED,
        )


class DocumentAuditView(APIView):
    """GET /api/v1/documents/{document_id}/audit/"""

    def get(self, request: Request, document_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        doc = get_object_or_404(
            SourceDocument, id=document_id, application=principal.application
        )
        events = AuditLog.objects.filter(
            target_type="SourceDocument", target_id=str(doc.id)
        ).order_by("created_at", "id")
        return Response(
            {
                "document_id": str(doc.id),
                "events": [
                    {
                        "id": ev.id,
                        "correlation_id": str(ev.correlation_id),
                        "actor_type": ev.actor_type,
                        "actor_id": ev.actor_id,
                        "actor_role": ev.actor_role,
                        "action": ev.action,
                        "metadata": ev.metadata,
                        "created_at": ev.created_at.isoformat(),
                    }
                    for ev in events
                ],
            }
        )
