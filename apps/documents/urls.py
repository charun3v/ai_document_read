"""URL routes for document registration, bulk upload, and audit endpoints."""

from django.urls import path

from apps.documents.views import (
    DocumentAuditView,
    DocumentBulkRegisterView,
    DocumentRegisterView,
)

urlpatterns = [
    path("documents/register/", DocumentRegisterView.as_view(), name="v1-document-register"),
    path(
        "documents/register-bulk/",
        DocumentBulkRegisterView.as_view(),
        name="v1-document-register-bulk",
    ),
    path(
        "documents/<uuid:document_id>/audit/",
        DocumentAuditView.as_view(),
        name="v1-document-audit",
    ),
]
