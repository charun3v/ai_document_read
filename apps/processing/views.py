"""Processing status, retry trigger, and service health endpoints."""

from __future__ import annotations

from uuid import UUID

import httpx
import valkey
from django.conf import settings
from django.db import connection
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.application_registry.authentication import ServicePrincipal
from apps.audit.services import record_audit_event
from apps.documents.models import SourceDocument
from apps.processing.models import (
    JobPriority,
    ProcessingJob,
    ProcessingStatus,
    map_user_facing_label,
)
from apps.processing.tasks import process_document_task


class HealthCheckView(APIView):
    """Liveness & readiness check across DB, Valkey broker, and local inference node."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        components: dict[str, str] = {}
        overall_ok = True

        # Database check
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            components["database"] = "ok"
        except Exception:
            components["database"] = "unavailable"
            overall_ok = False

        # Valkey broker check
        try:
            client = valkey.from_url(settings.CELERY_BROKER_URL, socket_timeout=0.5)
            client.ping()
            components["broker"] = "ok"
        except Exception:
            components["broker"] = "unavailable"
            overall_ok = False

        # Local Ollama inference check
        try:
            resp = httpx.get(f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags", timeout=1.0)
            components["inference"] = "ok" if resp.status_code == 200 else "degraded"
        except Exception:
            components["inference"] = "unavailable"
            overall_ok = False

        http_status = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if components["database"] != "ok"
            else status.HTTP_200_OK
        )
        return Response(
            {"status": "ok" if overall_ok else "degraded", "components": components},
            status=http_status,
        )


QUEUE_BY_PRIORITY: dict[str, str] = {
    JobPriority.URGENT: "urgent_queue",
    JobPriority.NORMAL: "ocr_queue",
    JobPriority.BULK: "bulk_queue",
}


def dispatch_processing_job(document: SourceDocument, *, priority: str = "NORMAL") -> ProcessingJob:
    """Create a ProcessingJob and enqueue on priority-routed Celery queue."""
    resolved_priority = priority if priority in JobPriority.values else JobPriority.NORMAL
    job = ProcessingJob.objects.create(
        document=document,
        priority=resolved_priority,
        status=ProcessingStatus.QUEUED,
    )
    queue_name = QUEUE_BY_PRIORITY.get(resolved_priority, "ocr_queue")
    try:
        async_result = process_document_task.apply_async(args=[str(job.id)], queue=queue_name)
        job.celery_task_id = str(getattr(async_result, "id", "") or "")
        job.save(update_fields=["celery_task_id"])
    except Exception as exc:
        job.status = ProcessingStatus.PENDING
        job.last_error_code = "BROKER_UNAVAILABLE"
        job.last_error_message = str(exc)[:300]
        job.save(update_fields=["status", "last_error_code", "last_error_message"])
    return job


class DocumentProcessView(APIView):
    """POST /api/v1/documents/{document_id}/process/"""

    def post(self, request: Request, document_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        doc = get_object_or_404(
            SourceDocument, id=document_id, application=principal.application
        )
        priority = str(request.data.get("priority", JobPriority.NORMAL)).upper()
        job = dispatch_processing_job(doc, priority=priority)

        record_audit_event(
            action="PROCESSING_REQUESTED",
            target_type="SourceDocument",
            target_id=doc.id,
            actor_type="USER",
            actor_id=principal.actor_id,
            actor_role=principal.actor_role,
            application_code=principal.app_code,
            correlation_id=getattr(request, "correlation_id", None),
            metadata={"job_id": str(job.id), "priority": job.priority},
        )
        return Response(
            {
                "job_id": str(job.id),
                "document_id": str(doc.id),
                "status": job.status,
                "queued_at": job.queued_at.isoformat(),
            },
            status=status.HTTP_202_ACCEPTED,
        )


class RetryFailedJobsView(APIView):
    """POST /api/v1/processing/retry-failed/ — Recover failed or broker-pending jobs."""

    def post(self, request: Request) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        pending_jobs = list(
            ProcessingJob.objects.filter(
                document__application=principal.application,
                status__in=[ProcessingStatus.FAILED, ProcessingStatus.PENDING],
            ).select_related("document")[:50]
        )
        retried = 0
        for job in pending_jobs:
            new_job = dispatch_processing_job(job.document, priority=job.priority)
            if new_job.status != ProcessingStatus.PENDING:
                retried += 1
        return Response({"found": len(pending_jobs), "retried": retried})


class DocumentStatusView(APIView):
    """GET /api/v1/documents/{document_id}/status/"""

    def get(self, request: Request, document_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        doc = get_object_or_404(
            SourceDocument, id=document_id, application=principal.application
        )
        target_doc = doc.resolve_canonical_document()
        latest_job = target_doc.processing_jobs.first()
        proc_status = latest_job.status if latest_job else None
        user_label = map_user_facing_label(
            ingest_status=target_doc.ingest_status,
            processing_status=proc_status,
            review_status=target_doc.review_status,
            identity_status=target_doc.identity_status,
        )
        return Response(
            {
                "document_id": str(doc.id),
                "canonical_document_id": str(target_doc.id),
                "is_duplicate": target_doc.id != doc.id,
                "ingest_status": target_doc.ingest_status,
                "processing_status": proc_status or ProcessingStatus.PENDING,
                "review_status": target_doc.review_status,
                "identity_status": target_doc.identity_status,
                "page_count": target_doc.page_count,
                "user_label": user_label,
            }
        )
