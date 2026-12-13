"""Application registry app configuration."""

from django.apps import AppConfig


class ApplicationRegistryConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.application_registry"
