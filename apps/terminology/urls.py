"""URL routes for terminology, FHIR R4 export, LIS ingestion, and staging."""

from django.urls import path

from apps.terminology.views import (
    LISORUIngestView,
    PatientFHIRBundleView,
    PatientStagingProposalView,
)

urlpatterns = [
    path(
        "patients/<str:uhid>/fhir-bundle/",
        PatientFHIRBundleView.as_view(),
        name="v1-patient-fhir-bundle",
    ),
    path(
        "patients/<str:uhid>/staging-proposal/",
        PatientStagingProposalView.as_view(),
        name="v1-patient-staging-proposal",
    ),
    path("ingest/lis-oru/", LISORUIngestView.as_view(), name="v1-ingest-lis-oru"),
]
