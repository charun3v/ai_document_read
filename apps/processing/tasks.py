"""Celery tasks for Phase 1 preprocessing, PDF extraction, and OCR fallback."""

from __future__ import annotations

import hashlib
import time

import structlog
from ai_engine.document_parsing.pdf_extractor import extract_pdf_pages
from ai_engine.ocr.fallback import preprocess_image_for_ocr, run_ocr_on_image_bytes
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.documents.models import DocumentPage, SourceDocument
from apps.documents.storage import read_artifact_bytes, save_artifact_bytes
from apps.extraction.services import run_phase2_extraction
from apps.processing.models import ProcessingAttempt, ProcessingJob, ProcessingStatus
from celery import shared_task

logger = structlog.get_logger(__name__)


def execute_processing_job(job: ProcessingJob, *, worker_name: str = "local") -> None:
    """Run deterministic PDF/image preprocessing and OCR extraction for a ProcessingJob."""
    t0 = time.monotonic()
    doc: SourceDocument = job.document
    attempt_num = job.attempts + 1

    job.attempts = attempt_num
    job.status = ProcessingStatus.PREPROCESSING
    job.started_at = job.started_at or timezone.now()
    job.save(update_fields=["attempts", "status", "started_at"])

    record_audit_event(
        action="PROCESSING_STARTED",
        target_type="SourceDocument",
        target_id=doc.id,
        actor_type="WORKER",
        actor_id=worker_name,
        application_code=doc.application.app_code,
        metadata={"job_id": str(job.id), "attempt": attempt_num},
    )

    preprocessing_methods: list[str] = []
    try:
        raw_bytes = read_artifact_bytes(doc.artifact_rel_path)
        all_texts: list[str] = []

        with transaction.atomic():
            DocumentPage.objects.filter(document=doc).delete()

            if doc.mime_type == "application/pdf":
                preprocessing_methods.extend(["pdfplumber_text", "pypdfium2_render"])
                pages = extract_pdf_pages(raw_bytes)
                for page in pages:
                    page_rel = save_artifact_bytes(
                        doc.id, f"page_{page.page_number:04d}.png", page.rendered_png_bytes
                    )
                    text = page.extracted_text
                    boxes = page.word_boxes
                    ocr_status = "SKIPPED_EMBEDDED_TEXT"
                    ocr_engine = "pdfplumber"

                    if not page.has_embedded_text and not page.is_blank:
                        job.status = ProcessingStatus.OCR
                        job.save(update_fields=["status"])
                        ocr_res = run_ocr_on_image_bytes(page.rendered_png_bytes)
                        text = ocr_res.text
                        boxes = ocr_res.word_boxes
                        ocr_status = ocr_res.status
                        ocr_engine = ocr_res.engine_used
                        preprocessing_methods.append("ocr_fallback")
                    elif page.is_blank:
                        ocr_status = "SKIPPED_BLANK"

                    all_texts.append(text)
                    DocumentPage.objects.create(
                        document=doc,
                        page_number=page.page_number,
                        has_embedded_text=page.has_embedded_text,
                        ocr_status=ocr_status,
                        ocr_engine=ocr_engine,
                        is_blank=page.is_blank,
                        quality_score=page.quality_score,
                        width_px=page.width_px,
                        height_px=page.height_px,
                        extracted_text=text,
                        word_boxes=boxes,
                        page_image_rel_path=page_rel,
                    )
            elif doc.mime_type in {"image/jpeg", "image/png", "image/tiff"}:
                job.status = ProcessingStatus.OCR
                job.save(update_fields=["status"])
                pil_img, is_blank, quality, img_methods = preprocess_image_for_ocr(raw_bytes)
                preprocessing_methods.extend(img_methods)
                ocr_res = run_ocr_on_image_bytes(raw_bytes)
                page_rel = save_artifact_bytes(doc.id, "page_0001.png", raw_bytes)
                w_px, h_px = pil_img.size
                all_texts.append(ocr_res.text)
                DocumentPage.objects.create(
                    document=doc,
                    page_number=1,
                    has_embedded_text=False,
                    ocr_status=ocr_res.status,
                    ocr_engine=ocr_res.engine_used,
                    is_blank=is_blank,
                    quality_score=quality,
                    width_px=w_px,
                    height_px=h_px,
                    extracted_text=ocr_res.text,
                    word_boxes=ocr_res.word_boxes,
                    page_image_rel_path=page_rel,
                )

            normalized = " ".join("\n".join(all_texts).split()).lower()
            doc.normalized_text_hash = (
                hashlib.sha256(normalized.encode("utf-8")).hexdigest() if normalized else ""
            )
            doc.save(update_fields=["normalized_text_hash", "updated_at"])

            job.status = ProcessingStatus.EXTRACTING
            job.save(update_fields=["status"])

        ext_run = run_phase2_extraction(doc)

        duration_ms = int((time.monotonic() - t0) * 1000)
        if ext_run is not None and ext_run.status in {"INFERENCE_UNAVAILABLE", "FAILED"}:
            job.status = ProcessingStatus.FAILED
            job.last_error_code = ext_run.status
            job.last_error_message = ext_run.error_message[:500]
            job.save(update_fields=["status", "last_error_code", "last_error_message"])
            ProcessingAttempt.objects.create(
                job=job,
                attempt_number=attempt_num,
                status=ProcessingStatus.FAILED,
                worker_name=worker_name,
                duration_ms=duration_ms,
                preprocessing_methods=sorted(set(preprocessing_methods)),
                error_detail=ext_run.error_message[:1000],
            )
            return

        job.status = ProcessingStatus.COMPLETED
        job.completed_at = timezone.now()
        job.last_error_code = ""
        job.last_error_message = ""
        job.save(
            update_fields=["status", "completed_at", "last_error_code", "last_error_message"]
        )
        ProcessingAttempt.objects.create(
            job=job,
            attempt_number=attempt_num,
            status=ProcessingStatus.COMPLETED,
            worker_name=worker_name,
            duration_ms=duration_ms,
            preprocessing_methods=sorted(set(preprocessing_methods)),
        )

        record_audit_event(
            action="PROCESSING_COMPLETED",
            target_type="SourceDocument",
            target_id=doc.id,
            actor_type="WORKER",
            actor_id=worker_name,
            application_code=doc.application.app_code,
            metadata={"job_id": str(job.id), "pages": doc.page_count},
        )
    except Exception as exc:
        duration_ms = int((time.monotonic() - t0) * 1000)
        job.status = ProcessingStatus.FAILED
        job.last_error_code = type(exc).__name__
        job.last_error_message = str(exc)[:500]
        job.save(update_fields=["status", "last_error_code", "last_error_message"])
        ProcessingAttempt.objects.create(
            job=job,
            attempt_number=attempt_num,
            status=ProcessingStatus.FAILED,
            worker_name=worker_name,
            duration_ms=duration_ms,
            preprocessing_methods=sorted(set(preprocessing_methods)),
            error_detail=str(exc)[:1000],
        )
        record_audit_event(
            action="PROCESSING_FAILED",
            target_type="SourceDocument",
            target_id=doc.id,
            actor_type="WORKER",
            actor_id=worker_name,
            application_code=doc.application.app_code,
            metadata={"job_id": str(job.id), "error_code": type(exc).__name__},
        )
        logger.error("document_processing_failed", job_id=str(job.id), error=type(exc).__name__)
        raise


@shared_task(bind=True, max_retries=3, default_retry_delay=15)  # type: ignore[misc]
def process_document_task(self: object, job_id: str) -> str:
    """Celery entrypoint with exponential retry backoff."""
    job = ProcessingJob.objects.select_related("document", "document__application").get(id=job_id)
    worker_name = getattr(getattr(self, "request", None), "hostname", "celery") or "celery"
    try:
        execute_processing_job(job, worker_name=worker_name)
    except Exception as exc:
        retries = getattr(getattr(self, "request", None), "retries", 0)
        if retries < 3 and hasattr(self, "retry"):
            raise self.retry(exc=exc, countdown=15 * (2**retries)) from exc  # type: ignore[attr-defined]
        raise
    return str(job.status)
