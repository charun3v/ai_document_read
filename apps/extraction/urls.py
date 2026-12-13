"""URL routes for extraction retrieval."""

from django.urls import path

from apps.extraction.views import DocumentExtractionsView, PatientAvailableExtractionsView

urlpatterns = [
    path(
        "documents/<uuid:document_id>/extractions/",
        DocumentExtractionsView.as_view(),
        name="v1-document-extractions",
    ),
    path(
        "patients/<str:uhid>/available-extractions/",
        PatientAvailableExtractionsView.as_view(),
        name="v1-patient-available-extractions",
    ),
]
