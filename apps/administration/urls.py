"""URL routes for administrative correction analytics and guideline KB."""

from django.urls import path

from apps.administration.views import (
    CorrectionAnalyticsView,
    GuidelineListCreateView,
    GuidelineRollbackView,
)

urlpatterns = [
    path(
        "admin/correction-analytics/",
        CorrectionAnalyticsView.as_view(),
        name="v1-admin-correction-analytics",
    ),
    path(
        "admin/guidelines/",
        GuidelineListCreateView.as_view(),
        name="v1-admin-guidelines",
    ),
    path(
        "admin/guidelines/<uuid:guideline_id>/rollback/",
        GuidelineRollbackView.as_view(),
        name="v1-admin-guideline-rollback",
    ),
]
