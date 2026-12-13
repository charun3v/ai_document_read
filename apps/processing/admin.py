"""Admin registration for processing jobs."""

from django.contrib import admin

from apps.processing.models import ProcessingAttempt, ProcessingJob


@admin.register(ProcessingJob)
class ProcessingJobAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("id", "document", "priority", "status", "attempts", "queued_at")
    list_filter = ("status", "priority")
    readonly_fields = ("queued_at", "started_at", "completed_at")


@admin.register(ProcessingAttempt)
class ProcessingAttemptAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("id", "job", "attempt_number", "status", "duration_ms", "created_at")
    list_filter = ("status",)
