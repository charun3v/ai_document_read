"""URL routes for classification segments and split/merge/reclassify actions."""

from django.urls import path

from apps.classification.views import (
    DocumentSegmentDetailView,
    DocumentSegmentMergeView,
    DocumentSegmentSplitView,
    DocumentSegmentsView,
)

urlpatterns = [
    path(
        "documents/<uuid:document_id>/segments/",
        DocumentSegmentsView.as_view(),
        name="v1-document-segments",
    ),
    path(
        "documents/<uuid:document_id>/segments/split/",
        DocumentSegmentSplitView.as_view(),
        name="v1-document-segments-split",
    ),
    path(
        "documents/<uuid:document_id>/segments/merge/",
        DocumentSegmentMergeView.as_view(),
        name="v1-document-segments-merge",
    ),
    path(
        "documents/<uuid:document_id>/segments/<uuid:segment_id>/",
        DocumentSegmentDetailView.as_view(),
        name="v1-document-segment-detail",
    ),
]
