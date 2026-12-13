"""URL routes for document registration and audit endpoints."""

from django.urls import path

from apps.documents.views import DocumentAuditView, DocumentRegisterView

urlpatterns = [
    path("documents/register/", DocumentRegisterView.as_view(), name="v1-document-register"),
    path(
        "documents/<uuid:document_id>/audit/",
        DocumentAuditView.as_view(),
        name="v1-document-audit",
    ),
]
