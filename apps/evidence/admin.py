"""Admin registration for evidence and patient identity checks."""

from django.contrib import admin

from apps.evidence.models import FieldEvidence, PatientIdentityCheck


@admin.register(FieldEvidence)
class FieldEvidenceAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("observation", "page_number", "evidence_quality", "created_at")
    list_filter = ("evidence_quality",)


@admin.register(PatientIdentityCheck)
class PatientIdentityCheckAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("document", "identity_status", "extracted_uhid", "checked_at")
    list_filter = ("identity_status",)
