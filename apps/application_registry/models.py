"""Registered hospital applications and zero-downtime secret rotation."""

from __future__ import annotations

import base64
import hashlib
import uuid
from datetime import timedelta

from cryptography.fernet import Fernet
from django.conf import settings
from django.db import models
from django.utils import timezone


def _get_fernet() -> Fernet:
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(raw_secret: str) -> str:
    return _get_fernet().encrypt(raw_secret.encode("utf-8")).decode("ascii")


def decrypt_secret(encrypted_secret: str) -> str:
    return _get_fernet().decrypt(encrypted_secret.encode("ascii")).decode("utf-8")


class RegisteredApplication(models.Model):
    """Hospital Django application authorized to communicate with AI-CDIS."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    app_code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True, default="")
    primary_secret_encrypted = models.TextField()
    secondary_secret_encrypted = models.TextField(blank=True, default="")
    secondary_expires_at = models.DateTimeField(null=True, blank=True)
    allowed_scopes = models.JSONField(default=list, blank=True)
    rate_limit_per_minute = models.PositiveIntegerField(default=120)
    webhook_url = models.URLField(blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["app_code"]

    def __str__(self) -> str:
        return f"{self.name} ({self.app_code})"

    def set_primary_secret(self, raw_secret: str) -> None:
        self.primary_secret_encrypted = encrypt_secret(raw_secret)

    def rotate_secret(self, new_secret: str, grace_hours: int = 24) -> None:
        """Promote new secret to primary while retaining previous secret during grace window."""
        self.secondary_secret_encrypted = self.primary_secret_encrypted
        self.secondary_expires_at = timezone.now() + timedelta(hours=grace_hours)
        self.primary_secret_encrypted = encrypt_secret(new_secret)

    def get_active_secrets(self) -> list[str]:
        """Return currently valid secrets (primary + unexpired secondary)."""
        secrets: list[str] = []
        if self.primary_secret_encrypted:
            secrets.append(decrypt_secret(self.primary_secret_encrypted))
        if (
            self.secondary_secret_encrypted
            and self.secondary_expires_at is not None
            and self.secondary_expires_at > timezone.now()
        ):
            secrets.append(decrypt_secret(self.secondary_secret_encrypted))
        return secrets
