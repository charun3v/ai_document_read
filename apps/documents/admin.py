"""Admin registration for documents and patient references."""

from django.contrib import admin

from apps.documents.models import DocumentPage, DocumentRelationship, DocumentType, SourceDocument
from apps.patients.models import MasterPatientReference, PatientAppCrosswalk


@admin.register(DocumentType)
class DocumentTypeAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("code", "name", "category", "parent", "is_active")
    list_filter = ("category", "is_active")


@admin.register(SourceDocument)
class SourceDocumentAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = (
        "id",
        "original_filename",
        "application",
        "ingest_status",
        "review_status",
        "identity_status",
        "created_at",
    )
    list_filter = ("ingest_status", "review_status", "identity_status", "application")
    readonly_fields = ("sha256_hash", "normalized_text_hash", "created_at", "updated_at")


@admin.register(DocumentPage)
class DocumentPageAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("document", "page_number", "has_embedded_text", "ocr_status", "is_blank")


@admin.register(DocumentRelationship)
class DocumentRelationshipAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("from_document", "relationship_type", "to_document", "created_at")


@admin.register(MasterPatientReference)
class MasterPatientReferenceAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("display_uhid", "normalized_uhid", "created_at")


@admin.register(PatientAppCrosswalk)
class PatientAppCrosswalkAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("application", "local_patient_id", "master_patient")
