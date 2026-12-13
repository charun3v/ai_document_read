"""Screen 3: Patient Clinical Overview UI with progressive disclosure."""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from apps.clinical_intelligence.services import (
    build_lab_trends,
    build_patient_timeline,
    evaluate_completeness_checklist,
    search_patient_documents,
)
from apps.patients.models import MasterPatientReference, normalize_uhid


@login_required
def patient_clinical_overview_view(request: HttpRequest, uhid: str) -> HttpResponse:
    """Display verified diagnosis, treatment timeline, lab trends, checklist, and Q&A."""
    patient = get_object_or_404(MasterPatientReference, normalized_uhid=normalize_uhid(uhid))
    disease_site = request.GET.get("disease_site", "PAEDIATRIC")
    timeline = build_patient_timeline(patient.display_uhid)
    trends = build_lab_trends(patient.display_uhid)
    checklist = evaluate_completeness_checklist(patient.display_uhid, disease_site=disease_site)

    search_result = None
    q = request.GET.get("q", "").strip()
    if q:
        search_result = search_patient_documents(uhid=patient.display_uhid, question=q)

    pending_docs = patient.documents.filter(review_status="PENDING").count()
    conflicts = patient.documents.filter(
        identity_status__in=["CONFLICTING_IDENTIFIERS", "CONFIRMED_MISMATCH"]
    ).count()

    return render(
        request,
        "clinical_intelligence/overview.html",
        {
            "patient": patient,
            "timeline": timeline["events"],
            "trends": trends["trends"],
            "checklist": checklist,
            "pending_docs": pending_docs,
            "conflicts": conflicts,
            "search_query": q,
            "search_result": search_result,
        },
    )
