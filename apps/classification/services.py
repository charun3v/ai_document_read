"""Services for manual segment splitting, merging, and reclassification."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.audit.services import record_audit_event
from apps.classification.models import ClassificationStatus, DocumentSegment
from apps.classification.taxonomy import ensure_default_document_types
from apps.documents.models import SourceDocument
from apps.extraction.services import extract_segment


def split_segment(
    *,
    segment: DocumentSegment,
    split_after_page: int,
    first_doc_type_code: str | None,
    second_doc_type_code: str,
    actor_id: str,
    actor_role: str,
    llm_client: Any = None,
) -> tuple[DocumentSegment, DocumentSegment]:
    """Split a DocumentSegment into two contiguous segments and re-extract."""
    if not (segment.start_page <= split_after_page < segment.end_page):
        raise ValidationError(
            {
                "split_after_page": (
                    f"Must be between {segment.start_page} and {segment.end_page - 1}."
                )
            }
        )

    taxonomy = ensure_default_document_types()
    second_type = taxonomy.get(second_doc_type_code)
    if second_type is None:
        raise ValidationError(
            {"second_doc_type": f"Unknown document type '{second_doc_type_code}'."}
        )

    first_type = (
        taxonomy.get(first_doc_type_code) if first_doc_type_code else segment.document_type
    )
    if first_type is None:
        raise ValidationError({"first_doc_type": f"Unknown document type '{first_doc_type_code}'."})

    old_end = segment.end_page
    with transaction.atomic():
        segment.end_page = split_after_page
        segment.document_type = first_type
        segment.classification_status = ClassificationStatus.MANUAL_CORRECTED
        segment.classification_method = "MANUAL_SPLIT"
        segment.save(
            update_fields=[
                "end_page",
                "document_type",
                "classification_status",
                "classification_method",
                "updated_at",
            ]
        )
        new_seg = DocumentSegment.objects.create(
            document=segment.document,
            start_page=split_after_page + 1,
            end_page=old_end,
            document_type=second_type,
            is_external_institution=segment.is_external_institution,
            classification_status=ClassificationStatus.MANUAL_CORRECTED,
            classification_method="MANUAL_SPLIT",
        )

    extract_segment(segment, llm_client=llm_client)
    extract_segment(new_seg, llm_client=llm_client)

    record_audit_event(
        action="SEGMENT_SPLIT",
        target_type="SourceDocument",
        target_id=segment.document_id,
        actor_type="USER",
        actor_id=actor_id,
        actor_role=actor_role,
        application_code=segment.document.application.app_code,
        metadata={
            "split_after_page": split_after_page,
            "first_segment": str(segment.id),
            "second_segment": str(new_seg.id),
        },
    )
    return segment, new_seg


def merge_segments(
    *,
    document: SourceDocument,
    segment_ids: list[UUID],
    merged_doc_type_code: str,
    actor_id: str,
    actor_role: str,
    llm_client: Any = None,
) -> DocumentSegment:
    """Merge contiguous segments belonging to a document into one segment."""
    if len(segment_ids) < 2:
        raise ValidationError({"segment_ids": "At least two segments are required to merge."})

    segs = list(
        DocumentSegment.objects.filter(document=document, id__in=segment_ids).order_by(
            "start_page"
        )
    )
    if len(segs) != len(segment_ids):
        raise ValidationError({"segment_ids": "One or more segments do not belong to document."})

    for idx in range(len(segs) - 1):
        if segs[idx].end_page + 1 != segs[idx + 1].start_page:
            raise ValidationError({"segment_ids": "Merged segments must be contiguous pages."})

    taxonomy = ensure_default_document_types()
    doc_type = taxonomy.get(merged_doc_type_code)
    if doc_type is None:
        raise ValidationError({"document_type": f"Unknown document type '{merged_doc_type_code}'."})

    primary = segs[0]
    new_end = segs[-1].end_page
    absorbed_ids = [s.id for s in segs[1:]]

    with transaction.atomic():
        DocumentSegment.objects.filter(id__in=absorbed_ids).delete()
        primary.end_page = new_end
        primary.document_type = doc_type
        primary.classification_status = ClassificationStatus.MANUAL_CORRECTED
        primary.classification_method = "MANUAL_MERGE"
        primary.save(
            update_fields=[
                "end_page",
                "document_type",
                "classification_status",
                "classification_method",
                "updated_at",
            ]
        )

    extract_segment(primary, llm_client=llm_client)

    record_audit_event(
        action="SEGMENT_MERGED",
        target_type="SourceDocument",
        target_id=document.id,
        actor_type="USER",
        actor_id=actor_id,
        actor_role=actor_role,
        application_code=document.application.app_code,
        metadata={"primary_segment": str(primary.id), "absorbed_count": len(absorbed_ids)},
    )
    return primary


def reclassify_segment(
    *,
    segment: DocumentSegment,
    doc_type_code: str,
    actor_id: str,
    actor_role: str,
    report_date: date | None = None,
    reporting_institution: str | None = None,
    is_external_institution: bool | None = None,
    llm_client: Any = None,
) -> DocumentSegment:
    """Manually correct a segment's document type or metadata and re-extract."""
    taxonomy = ensure_default_document_types()
    doc_type = taxonomy.get(doc_type_code)
    if doc_type is None:
        raise ValidationError({"document_type": f"Unknown document type '{doc_type_code}'."})

    prev_code = segment.document_type.code
    segment.document_type = doc_type
    segment.classification_status = ClassificationStatus.MANUAL_CORRECTED
    segment.classification_method = "MANUAL_CORRECTION"
    if report_date is not None:
        segment.report_date = report_date
    if reporting_institution is not None:
        segment.reporting_institution = reporting_institution
    if is_external_institution is not None:
        segment.is_external_institution = is_external_institution
    segment.save()

    extract_segment(segment, llm_client=llm_client)

    record_audit_event(
        action="SEGMENT_RECLASSIFIED",
        target_type="SourceDocument",
        target_id=segment.document_id,
        actor_type="USER",
        actor_id=actor_id,
        actor_role=actor_role,
        application_code=segment.document.application.app_code,
        metadata={"previous_type": prev_code, "new_type": doc_type_code},
    )
    return segment
