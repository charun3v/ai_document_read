"""URL routes for clinician review worklist and split-screen verification UI."""

from django.urls import path

from apps.review.ui_views import review_worklist_view, split_screen_review_view

urlpatterns = [
    path("worklist/", review_worklist_view, name="ui-review-worklist"),
    path("segments/<uuid:segment_id>/", split_screen_review_view, name="ui-review-segment"),
]
