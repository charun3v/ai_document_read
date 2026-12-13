"""URL routes for processing and health endpoints."""

from django.urls import path

from apps.processing.views import (
    DocumentProcessView,
    DocumentStatusView,
    HealthCheckView,
    RetryFailedJobsView,
)

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="v1-health"),
    path("processing/retry-failed/", RetryFailedJobsView.as_view(), name="v1-retry-failed"),
    path(
        "documents/<uuid:document_id>/process/",
        DocumentProcessView.as_view(),
        name="v1-document-process",
    ),
    path(
        "documents/<uuid:document_id>/status/",
        DocumentStatusView.as_view(),
        name="v1-document-status",
    ),
]
