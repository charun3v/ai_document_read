"""Root URL configuration for AI-CDIS."""

from __future__ import annotations

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    path("api/v1/", include("apps.processing.urls")),
    path("api/v1/", include("apps.documents.urls")),
    path("api/v1/", include("apps.classification.urls")),
    path("api/v1/", include("apps.extraction.urls")),
    path("api/v1/", include("apps.evidence.urls")),
    path("api/v1/", include("apps.review.urls")),
    path("api/v1/", include("apps.integrations.urls")),
    path("api/v1/", include("apps.clinical_intelligence.urls")),
    path("api/v1/", include("apps.terminology.urls")),
    path("api/v1/", include("apps.administration.urls")),
    path("review/", include("apps.review.ui_urls")),
]
