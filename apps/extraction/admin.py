"""Admin registration for extraction schemas, model registry, runs, and observations."""

from django.contrib import admin

from apps.extraction.models import (
    ExtractedObservation,
    ExtractionRun,
    ExtractionSchemaVersion,
    ModelRegistry,
)


@admin.register(ExtractionSchemaVersion)
class ExtractionSchemaVersionAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("schema_code", "version", "document_type", "lifecycle_state", "created_at")
    list_filter = ("lifecycle_state", "document_type")


@admin.register(ModelRegistry)
class ModelRegistryAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("model_identifier", "provider", "is_active", "timeout_seconds")
    list_filter = ("provider", "is_active")


@admin.register(ExtractionRun)
class ExtractionRunAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("id", "segment", "schema_version", "status", "raw_output_valid", "duration_ms")
    list_filter = ("status", "raw_output_valid")


@admin.register(ExtractedObservation)
class ExtractedObservationAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = (
        "concept_code",
        "master_patient",
        "presence_state",
        "validation_status",
        "review_status",
    )
    list_filter = ("presence_state", "validation_status", "review_status", "criticality")
