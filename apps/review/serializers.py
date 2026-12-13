"""Serializers for Phase 3 review locking, drafts, submissions, and identity overrides."""

from __future__ import annotations

from rest_framework import serializers

from apps.documents.models import PatientIdentityStatus
from apps.review.models import ReviewAction


class ReviewLockRequestSerializer(serializers.Serializer):  # type: ignore[type-arg]
    segment_id = serializers.UUIDField()
    ttl_minutes = serializers.IntegerField(min_value=1, max_value=60, default=15)
    force_handover = serializers.BooleanField(default=False)


class ReviewDraftSerializer(serializers.Serializer):  # type: ignore[type-arg]
    lock_token = serializers.UUIDField()
    expected_version = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    draft_state = serializers.DictField()


class FieldDecisionSerializer(serializers.Serializer):  # type: ignore[type-arg]
    observation_id = serializers.UUIDField()
    action = serializers.ChoiceField(choices=ReviewAction.choices)
    corrected_value = serializers.JSONField(required=False, allow_null=True)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class ReviewSubmitSerializer(serializers.Serializer):  # type: ignore[type-arg]
    segment_id = serializers.UUIDField()
    lock_token = serializers.UUIDField()
    decisions = FieldDecisionSerializer(many=True)

    def validate_decisions(self, value: list[dict[str, object]]) -> list[dict[str, object]]:
        if not value:
            raise serializers.ValidationError("At least one decision is required.")
        return value


class IdentityOverrideSerializer(serializers.Serializer):  # type: ignore[type-arg]
    reason = serializers.CharField(min_length=3)
    resolved_status = serializers.ChoiceField(
        choices=[PatientIdentityStatus.MATCHED, PatientIdentityStatus.PROBABLE_MATCH],
        default=PatientIdentityStatus.MATCHED,
    )
