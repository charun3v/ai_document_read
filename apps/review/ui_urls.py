"""URL routes for clinician review worklist, split-screen, and segment editor UI."""

from django.urls import path

from apps.administration.views import admin_analytics_dashboard_view
from apps.clinical_intelligence.ui_views import patient_clinical_overview_view
from apps.review.ui_views import (
    manage_segments_view,
    review_worklist_view,
    split_screen_review_view,
)

urlpatterns = [
    path("worklist/", review_worklist_view, name="ui-review-worklist"),
    path("segments/<uuid:segment_id>/", split_screen_review_view, name="ui-review-segment"),
    path(
        "documents/<uuid:document_id>/segments/",
        manage_segments_view,
        name="ui-manage-segments",
    ),
    path(
        "patients/<str:uhid>/overview/",
        patient_clinical_overview_view,
        name="ui-patient-overview",
    ),
    path(
        "admin/analytics/",
        admin_analytics_dashboard_view,
        name="ui-admin-analytics",
    ),
]
