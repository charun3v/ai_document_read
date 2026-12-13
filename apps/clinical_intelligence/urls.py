"""URL routes for Phase 7 clinical intelligence APIs."""

from django.urls import path

from apps.clinical_intelligence.views import (
    PatientCompletenessView,
    PatientConfirmLesionMatchView,
    PatientDocumentSearchView,
    PatientLabTrendsView,
    PatientSerialImagingView,
    PatientSummaryDetailView,
    PatientSummaryView,
    PatientTimelineView,
)

urlpatterns = [
    path(
        "patients/<str:uhid>/timeline/", PatientTimelineView.as_view(), name="v1-patient-timeline"
    ),
    path(
        "patients/<str:uhid>/lab-trends/",
        PatientLabTrendsView.as_view(),
        name="v1-patient-lab-trends",
    ),
    path(
        "patients/<str:uhid>/serial-imaging/",
        PatientSerialImagingView.as_view(),
        name="v1-patient-serial-imaging",
    ),
    path(
        "patients/<str:uhid>/serial-imaging/confirm-match/",
        PatientConfirmLesionMatchView.as_view(),
        name="v1-patient-confirm-lesion",
    ),
    path(
        "patients/<str:uhid>/completeness/",
        PatientCompletenessView.as_view(),
        name="v1-patient-completeness",
    ),
    path(
        "patients/<str:uhid>/summaries/",
        PatientSummaryView.as_view(),
        name="v1-patient-summaries",
    ),
    path(
        "summaries/<uuid:summary_id>/",
        PatientSummaryDetailView.as_view(),
        name="v1-summary-detail",
    ),
    path(
        "patients/<str:uhid>/search/",
        PatientDocumentSearchView.as_view(),
        name="v1-patient-search",
    ),
]
