"""Serializers and REST views for population preview and integration receipts."""

from __future__ import annotations

from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.application_registry.authentication import ServicePrincipal
from apps.integrations.models import DeliveryStatus
from apps.integrations.services import generate_population_preview, record_integration_receipt


class FieldMappingItemSerializer(serializers.Serializer):  # type: ignore[type-arg]
    target_field = serializers.CharField(max_length=128)
    concept_code = serializers.CharField(max_length=128)
    critical = serializers.BooleanField(default=False)
    protected = serializers.BooleanField(default=False)


class PopulationPreviewSerializer(serializers.Serializer):  # type: ignore[type-arg]
    master_patient_id = serializers.CharField(max_length=64)
    target_form = serializers.CharField(max_length=128)
    field_mappings = FieldMappingItemSerializer(many=True)
    allowed_doc_types = serializers.ListField(
        child=serializers.CharField(max_length=64), required=False, default=list
    )
    existing_verified_data = serializers.DictField(required=False, default=dict)
    current_draft_data = serializers.DictField(required=False, default=dict)
    require_approved_only = serializers.BooleanField(required=False, default=False)


class IntegrationReceiptSerializer(serializers.Serializer):  # type: ignore[type-arg]
    master_patient_id = serializers.CharField(max_length=64)
    review_session_id = serializers.UUIDField(required=False, allow_null=True)
    target_form = serializers.CharField(max_length=128)
    target_model = serializers.CharField(max_length=128)
    local_record_ids = serializers.ListField(child=serializers.CharField(), default=list)
    persisted_fields = serializers.ListField(child=serializers.CharField(), default=list)
    delivery_status = serializers.ChoiceField(
        choices=DeliveryStatus.choices, default=DeliveryStatus.SAVED
    )
    persisted_at = serializers.DateTimeField()


class PopulationPreviewView(APIView):
    """POST /api/v1/population-preview/"""

    def post(self, request: Request) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        serializer = PopulationPreviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        result = generate_population_preview(
            application=principal.application,
            master_patient_id=data["master_patient_id"],
            target_form=data["target_form"],
            field_mappings=data["field_mappings"],
            allowed_doc_types=data.get("allowed_doc_types") or None,
            existing_verified_data=data.get("existing_verified_data"),
            current_draft_data=data.get("current_draft_data"),
            require_approved_only=data.get("require_approved_only", False),
        )
        return Response(result, status=status.HTTP_200_OK)


class IntegrationReceiptView(APIView):
    """POST /api/v1/integration-receipts/"""

    def post(self, request: Request) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        idem_key = request.headers.get("Idempotency-Key", "").strip()
        if not idem_key:
            raise ValidationError({"Idempotency-Key": "Idempotency-Key header is required."})

        serializer = IntegrationReceiptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        receipt, replayed = record_integration_receipt(
            application=principal.application,
            idempotency_key=idem_key,
            master_patient_id=data["master_patient_id"],
            target_form=data["target_form"],
            target_model=data["target_model"],
            local_record_ids=data["local_record_ids"],
            persisted_fields=data["persisted_fields"],
            persisted_at=data["persisted_at"],
            review_session_id=data.get("review_session_id"),
            delivery_status=data["delivery_status"],
            correlation_id=getattr(request, "correlation_id", None),
        )
        return Response(
            {
                "receipt_id": str(receipt.id),
                "recorded": True,
                "idempotent_replay": replayed,
                "delivery_status": receipt.delivery_status,
            },
            status=status.HTTP_200_OK if replayed else status.HTTP_201_CREATED,
        )
