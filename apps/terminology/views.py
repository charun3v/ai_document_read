"""REST views for FHIR R4 export, LIS/HL7 ingestion, and staging bridge."""

from __future__ import annotations

from uuid import uuid4

from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.application_registry.authentication import ServicePrincipal
from apps.terminology.fhir_mappers import build_fhir_r4_bundle
from apps.terminology.hl7_lis_ris import ingest_hl7_oru_message
from apps.terminology.staging_bridge import compute_staging_proposal


class HL7IngestSerializer(serializers.Serializer):  # type: ignore[type-arg]
    source_message_id = serializers.CharField(max_length=128, required=False, default="")
    raw_hl7 = serializers.CharField(min_length=10)


class PatientFHIRBundleView(APIView):
    """GET /api/v1/patients/{uhid}/fhir-bundle/"""

    def get(self, request: Request, uhid: str) -> Response:
        return Response(build_fhir_r4_bundle(uhid))


class PatientStagingProposalView(APIView):
    """GET /api/v1/patients/{uhid}/staging-proposal/"""

    def get(self, request: Request, uhid: str) -> Response:
        system = request.query_params.get("staging_system", "AJCC")
        edition = request.query_params.get("staging_edition", "8th")
        return Response(
            compute_staging_proposal(uhid=uhid, staging_system=system, staging_edition=edition)
        )


class LISORUIngestView(APIView):
    """POST /api/v1/ingest/lis-oru/"""

    def post(self, request: Request) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        serializer = HL7IngestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        msg_id = data["source_message_id"] or f"hl7-{uuid4()}"
        res = ingest_hl7_oru_message(
            application=principal.application,
            raw_hl7=data["raw_hl7"],
            source_message_id=msg_id,
            actor_id=principal.actor_id,
        )
        return Response(res, status=status.HTTP_201_CREATED)
