"""URL routes for integration preview and receipt endpoints."""

from django.urls import path

from apps.integrations.views import IntegrationReceiptView, PopulationPreviewView

urlpatterns = [
    path("population-preview/", PopulationPreviewView.as_view(), name="v1-population-preview"),
    path("integration-receipts/", IntegrationReceiptView.as_view(), name="v1-integration-receipts"),
]
