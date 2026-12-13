"""Admin registration for RegisteredApplication."""

from django.contrib import admin

from apps.application_registry.models import RegisteredApplication


@admin.register(RegisteredApplication)
class RegisteredApplicationAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("app_code", "name", "is_active", "rate_limit_per_minute", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("app_code", "name")
    exclude = ("primary_secret_encrypted", "secondary_secret_encrypted")
