"""Register a local hospital client application (e.g. pead-mdt) and seed document taxonomy."""

from __future__ import annotations

import secrets
from typing import Any

from apps.application_registry.models import RegisteredApplication
from apps.classification.taxonomy import ensure_default_document_types
from django.core.management.base import BaseCommand, CommandParser


class Command(BaseCommand):
    help = "Seed document taxonomy and create/rotate credentials for a hospital client app."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--app-id",
            default="pead-mdt",
            help="Slug app_code for the hospital app",
        )
        parser.add_argument(
            "--name",
            default="Paediatric Oncology MDT",
            help="Human-readable application name",
        )
        parser.add_argument(
            "--secret",
            default="",
            help="Optional explicit shared secret (auto-generated securely if omitted)",
        )

    def handle(self, *args: Any, **options: Any) -> str:
        ensure_default_document_types()
        app_code = str(options["app_id"]).strip()
        name = str(options["name"]).strip()
        raw_secret = str(options["secret"]).strip() or secrets.token_urlsafe(32)

        app, created = RegisteredApplication.objects.get_or_create(
            app_code=app_code,
            defaults={
                "name": name,
                "description": "Local pilot client integration",
                "primary_secret_encrypted": "",
                "allowed_scopes": ["documents:write", "documents:read", "reviews:write"],
                "is_active": True,
            },
        )
        app.name = name
        app.set_primary_secret(raw_secret)
        app.is_active = True
        app.save()

        action = "Created" if created else "Updated"
        self.stdout.write(
            self.style.SUCCESS(
                f"{action} RegisteredApplication app_code={app.app_code!r} (id={app.id})."
            )
        )
        self.stdout.write(f"AI_CDIS_APP_ID={app.app_code}")
        self.stdout.write(f"AI_CDIS_SECRET={raw_secret}")
        return app.app_code
