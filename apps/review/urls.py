"""URL routes for review REST APIs."""

from django.urls import path

from apps.review.views import (
    DocumentIdentityOverrideView,
    ReviewDraftView,
    ReviewLockView,
    ReviewSubmitView,
    WorklistAPIView,
)

urlpatterns = [
    path("reviews/lock/", ReviewLockView.as_view(), name="v1-review-lock"),
    path("reviews/<uuid:session_id>/draft/", ReviewDraftView.as_view(), name="v1-review-draft"),
    path("reviews/", ReviewSubmitView.as_view(), name="v1-review-submit"),
    path(
        "documents/<uuid:document_id>/identity-override/",
        DocumentIdentityOverrideView.as_view(),
        name="v1-document-identity-override",
    ),
    path("worklist/", WorklistAPIView.as_view(), name="v1-worklist"),
]
