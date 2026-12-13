"""Admin registration for ClinicalGuidelineDocument."""

from django.contrib import admin

from apps.administration.models import ClinicalGuidelineDocument


@admin.register(ClinicalGuidelineDocument)
class ClinicalGuidelineDocumentAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("title", "slug", "version", "lifecycle_state", "effective_date", "approved_by")
    list_filter = ("lifecycle_state",)
