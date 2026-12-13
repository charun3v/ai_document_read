"""URL routes for evidence retrieval."""

from django.urls import path

from apps.evidence.views import DocumentEvidencePageImageView, DocumentEvidenceView

urlpatterns = [
    path(
        "documents/<uuid:document_id>/evidence/",
        DocumentEvidenceView.as_view(),
        name="v1-document-evidence",
    ),
    path(
        "documents/<uuid:document_id>/evidence/page/<int:page_number>/",
        DocumentEvidencePageImageView.as_view(),
        name="v1-document-evidence-page",
    ),
]
