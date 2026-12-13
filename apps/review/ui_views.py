"""Clinician-facing server-rendered review worklist and split-screen verification UI."""

from __future__ import annotations

import json
from uuid import UUID, uuid4

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.roles import ClinicalRole, can_approve_routine
from apps.classification.models import DocumentSegment
from apps.classification.services import merge_segments, reclassify_segment, split_segment
from apps.classification.taxonomy import ensure_default_document_types
from apps.documents.models import (
    DocumentPage,
    DocumentReviewStatus,
    PatientIdentityStatus,
    SourceDocument,
)
from apps.evidence.views import sign_page_token
from apps.extraction.models import ExtractedObservation
from apps.processing.models import map_user_facing_label
from apps.review.models import ReviewAction
from apps.review.services import (
    BLOCKING_IDENTITY_STATES,
    ReviewLockConflictError,
    acquire_review_lock,
    save_review_draft,
    submit_review_decisions,
)


def _resolve_ui_role(request: HttpRequest) -> str:
    """Resolve user clinical role from group membership or staff/superuser defaults."""
    user = request.user
    if user.is_superuser:
        return ClinicalRole.CONSULTANT
    group_names = {g.name.upper() for g in user.groups.all()}
    for role in [
        ClinicalRole.CONSULTANT,
        ClinicalRole.RESIDENT,
        ClinicalRole.NURSING,
        ClinicalRole.FRONT_DESK,
        ClinicalRole.ADMIN,
    ]:
        if role in group_names:
            return role
    return ClinicalRole.RESIDENT if user.is_staff else ClinicalRole.FRONT_DESK


@login_required
def review_worklist_view(request: HttpRequest) -> HttpResponse:
    """Central review worklist displaying plain clinical status labels."""
    qs = (
        DocumentSegment.objects.select_related(
            "document", "document__master_patient", "document__application", "document_type"
        )
        .prefetch_related("document__processing_jobs")
        .order_by("-document__created_at")
    )

    uhid_q = request.GET.get("uhid", "").strip()
    if uhid_q:
        qs = qs.filter(document__master_patient__display_uhid__icontains=uhid_q)

    status_q = request.GET.get("status", "").strip()
    if status_q:
        qs = qs.filter(document__review_status=status_q)

    rows = []
    for seg in qs[:100]:
        doc = seg.document
        job = doc.processing_jobs.first()
        rows.append(
            {
                "segment": seg,
                "document": doc,
                "patient_uhid": doc.master_patient.display_uhid,
                "user_label": map_user_facing_label(
                    ingest_status=doc.ingest_status,
                    processing_status=job.status if job else None,
                    review_status=doc.review_status,
                    identity_status=doc.identity_status,
                ),
            }
        )

    return render(
        request,
        "review/worklist.html",
        {"rows": rows, "uhid_query": uhid_q, "status_query": status_q},
    )


@login_required
def split_screen_review_view(request: HttpRequest, segment_id: UUID) -> HttpResponse:
    """Split-screen verification workspace: left document viewer, right proposed fields."""
    segment = get_object_or_404(
        DocumentSegment.objects.select_related(
            "document", "document__master_patient", "document__application", "document_type"
        ),
        id=segment_id,
    )
    doc = segment.document
    role = _resolve_ui_role(request)
    reviewer_id = request.user.get_username()

    if not can_approve_routine(role):
        return HttpResponseForbidden(
            "Only Residents or Consultants may open clinical verification."
        )

    lock_error = ""
    session = None
    try:
        session = acquire_review_lock(
            segment=segment,
            application=doc.application,
            reviewer_id=reviewer_id,
            reviewer_role=role,
        )
    except ReviewLockConflictError as exc:
        lock_error = str(exc)

    action_message = ""
    if request.method == "POST" and session is not None:
        intent = request.POST.get("intent", "approve")
        lock_token = UUID(request.POST.get("lock_token", str(session.lock_token)))

        if intent == "save_draft":
            draft_payload = {
                k: v for k, v in request.POST.items() if k.startswith(("val_", "action_"))
            }
            save_review_draft(
                session=session,
                lock_token=lock_token,
                expected_version=session.version,
                draft_state=draft_payload,
            )
            action_message = "Draft saved."
        else:
            observations = list(ExtractedObservation.objects.filter(segment=segment))
            decisions = []
            for obs in observations:
                oid = str(obs.id)
                act = request.POST.get(f"action_{oid}", "")
                if not act:
                    continue
                if act == ReviewAction.EDIT:
                    corr = request.POST.get(f"val_{oid}", "")
                    decisions.append(
                        {"observation_id": oid, "action": act, "corrected_value": corr}
                    )
                else:
                    decisions.append({"observation_id": oid, "action": act})

            if decisions:
                try:
                    submit_review_decisions(
                        segment=segment,
                        application=doc.application,
                        reviewer_id=reviewer_id,
                        reviewer_role=role,
                        lock_token=lock_token,
                        idempotency_key=request.POST.get("idempotency_key", str(uuid4())),
                        decisions=decisions,
                    )
                    if intent == "approve_next":
                        next_seg = (
                            DocumentSegment.objects.filter(
                                document__review_status=DocumentReviewStatus.PENDING
                            )
                            .exclude(id=segment.id)
                            .order_by("document__created_at")
                            .first()
                        )
                        if next_seg is not None:
                            return redirect("ui-review-segment", segment_id=next_seg.id)
                    return redirect("ui-review-segment", segment_id=segment.id)
                except (PermissionDenied, ValidationError, ReviewLockConflictError) as exc:
                    action_message = str(exc)

    pages = list(
        DocumentPage.objects.filter(
            document=doc,
            page_number__gte=segment.start_page,
            page_number__lte=segment.end_page,
        ).order_by("page_number")
    )
    page_items = []
    for p in pages:
        tok = sign_page_token(
            document_id=doc.id, page_number=p.page_number, app_code=doc.application.app_code
        )
        img_url = reverse(
            "v1-document-evidence-page",
            kwargs={"document_id": doc.id, "page_number": p.page_number},
        )
        page_items.append(
            {
                "page_number": p.page_number,
                "url": f"{img_url}?token={tok}",
                "width_px": p.width_px or 800,
                "height_px": p.height_px or 1100,
            }
        )

    observations = list(
        ExtractedObservation.objects.filter(segment=segment).prefetch_related("evidence_items")
    )
    obs_rows = []
    for obs in observations:
        ev = obs.evidence_items.first()
        obs_rows.append(
            {
                "obs": obs,
                "evidence": ev,
                "bbox_json": json.dumps(ev.bbox) if ev and ev.bbox else "null",
                "page_number": ev.page_number if ev else segment.start_page,
                "is_not_reported": obs.presence_state == "NOT_REPORTED",
                "is_critical": obs.criticality == "CRITICAL",
            }
        )

    id_check = getattr(doc, "identity_check", None)
    identity_blocked = doc.identity_status in BLOCKING_IDENTITY_STATES and not (
        id_check and id_check.override_reason
    )
    return render(
        request,
        "review/split_screen.html",
        {
            "segment": segment,
            "document": doc,
            "patient_uhid": doc.master_patient.display_uhid,
            "role": role,
            "session": session,
            "lock_error": lock_error,
            "action_message": action_message,
            "identity_blocked": identity_blocked,
            "identity_matched": doc.identity_status == PatientIdentityStatus.MATCHED,
            "pages_json": json.dumps(page_items),
            "pages": page_items,
            "obs_rows": obs_rows,
            "idempotency_key": str(uuid4()),
        },
    )


@login_required
def manage_segments_view(request: HttpRequest, document_id: UUID) -> HttpResponse:
    """Allow clinicians to split, merge, or reclassify logical segments inside a PDF."""
    doc = get_object_or_404(
        SourceDocument.objects.select_related("master_patient"), id=document_id
    )
    role = _resolve_ui_role(request)
    if not can_approve_routine(role):
        return HttpResponseForbidden("Only Residents or Consultants may adjust segments.")

    ensure_default_document_types()
    error_msg = ""
    if request.method == "POST":
        action = request.POST.get("segment_action", "")
        actor = request.user.get_username()
        try:
            if action == "split":
                seg = get_object_or_404(
                    DocumentSegment, id=request.POST.get("segment_id"), document=doc
                )
                split_segment(
                    segment=seg,
                    split_after_page=int(request.POST.get("split_after_page", "1")),
                    first_doc_type_code=request.POST.get("first_doc_type") or None,
                    second_doc_type_code=str(request.POST.get("second_doc_type", "UNCLASSIFIED")),
                    actor_id=actor,
                    actor_role=role,
                )
            elif action == "merge":
                seg_ids = [UUID(x) for x in request.POST.getlist("segment_ids")]
                merge_segments(
                    document=doc,
                    segment_ids=seg_ids,
                    merged_doc_type_code=str(request.POST.get("merged_doc_type", "UNCLASSIFIED")),
                    actor_id=actor,
                    actor_role=role,
                )
            elif action == "reclassify":
                seg = get_object_or_404(
                    DocumentSegment, id=request.POST.get("segment_id"), document=doc
                )
                reclassify_segment(
                    segment=seg,
                    doc_type_code=str(request.POST.get("document_type", "UNCLASSIFIED")),
                    actor_id=actor,
                    actor_role=role,
                )
            return redirect("ui-manage-segments", document_id=doc.id)
        except Exception as exc:
            error_msg = str(exc)

    segments = list(
        DocumentSegment.objects.filter(document=doc).select_related("document_type")
    )
    from apps.documents.models import DocumentType

    doc_types = list(DocumentType.objects.filter(is_active=True).order_by("name"))
    return render(
        request,
        "review/manage_segments.html",
        {
            "document": doc,
            "segments": segments,
            "doc_types": doc_types,
            "error_msg": error_msg,
        },
    )
