"""URL routes for classification segments."""

from django.urls import path

from apps.classification.views import DocumentSegmentsView

urlpatterns = [
    path(
        "documents/<uuid:document_id>/segments/",
        DocumentSegmentsView.as_view(),
        name="v1-document-segments",
    ),
]
