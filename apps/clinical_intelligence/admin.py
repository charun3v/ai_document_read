"""Admin registration for clinical intelligence models."""

from django.contrib import admin

from apps.clinical_intelligence.models import (
    ClinicalSummaryDraft,
    CompletenessChecklistConfig,
    LesionTrackingLink,
)


@admin.register(LesionTrackingLink)
class LesionTrackingLinkAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("master_patient", "lesion_label", "match_status", "confirmed_by")
    list_filter = ("match_status",)


@admin.register(CompletenessChecklistConfig)
class CompletenessChecklistConfigAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("disease_site", "version", "is_active", "created_at")
    list_filter = ("is_active", "disease_site")


@admin.register(ClinicalSummaryDraft)
class ClinicalSummaryDraftAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("master_patient", "summary_type", "status", "created_by", "updated_at")
    list_filter = ("summary_type", "status")
