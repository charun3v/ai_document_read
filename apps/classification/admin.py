"""Admin registration for DocumentSegment."""

from django.contrib import admin

from apps.classification.models import DocumentSegment


@admin.register(DocumentSegment)
class DocumentSegmentAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("document", "start_page", "end_page", "document_type", "classification_status")
    list_filter = ("classification_status", "document_type")
