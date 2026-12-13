"""Admin registration for IntegrationReceipt."""

from django.contrib import admin
from django.http import HttpRequest

from apps.integrations.models import IntegrationReceipt


@admin.register(IntegrationReceipt)
class IntegrationReceiptAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = (
        "application",
        "master_patient",
        "target_form",
        "target_model",
        "delivery_status",
        "persisted_at",
    )
    list_filter = ("application", "delivery_status")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False
