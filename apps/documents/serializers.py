"""Serializers for document registration and audit endpoints."""

from __future__ import annotations

from rest_framework import serializers


class PatientContextSerializer(serializers.Serializer):  # type: ignore[type-arg]
    full_name = serializers.CharField(required=False, allow_blank=True, default="")
    dob = serializers.DateField(required=False, allow_null=True)
    age_years = serializers.FloatField(required=False, allow_null=True)
    sex = serializers.CharField(required=False, allow_blank=True, default="")
    disease_site_hint = serializers.CharField(required=False, allow_blank=True, default="")


class DocumentRegisterSerializer(serializers.Serializer):  # type: ignore[type-arg]
    source_doc_id = serializers.CharField(max_length=128)
    master_patient_id = serializers.CharField(max_length=64)
    local_patient_id = serializers.CharField(required=False, allow_blank=True, default="")
    patient_context = PatientContextSerializer(required=False, default=dict)
    sha256 = serializers.RegexField(regex=r"^[a-fA-F0-9]{64}$", required=False)
    original_filename = serializers.CharField(max_length=255)
    mime_type = serializers.CharField(max_length=128, required=False, default="application/pdf")
    upload_timestamp = serializers.DateTimeField()
    uploader_id = serializers.CharField(max_length=128)
    uploader_role = serializers.CharField(max_length=32)
    encounter_id = serializers.CharField(required=False, allow_blank=True, default="")
    is_external_institution = serializers.BooleanField(required=False, default=False)
    processing_mode = serializers.ChoiceField(
        choices=["AUTO", "MANUAL", "URGENT"], required=False, default="AUTO"
    )
    file_base64 = serializers.CharField(required=False, allow_blank=True, default="")
