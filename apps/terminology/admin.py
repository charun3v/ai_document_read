"""Admin registration for TerminologyMapping."""

from django.contrib import admin

from apps.terminology.models import TerminologyMapping


@admin.register(TerminologyMapping)
class TerminologyMappingAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = (
        "concept_code",
        "terminology_system",
        "normalized_code",
        "is_human_confirmed",
        "license_reviewed",
    )
    list_filter = ("terminology_system", "is_human_confirmed", "license_reviewed")
