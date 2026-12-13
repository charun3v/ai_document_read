"""URL routes for clinician review worklist, split-screen, and segment editor UI."""

from django.urls import path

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
]
