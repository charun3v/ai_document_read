"""Master patient identifier models (UHID-centric)."""

from __future__ import annotations

import re
import uuid

from django.db import models


def normalize_uhid(raw_uhid: str) -> str:
    """Canonicalize UHID for matching by trimming, uppercasing, and removing spaces/dashes."""
    cleaned = re.sub(r"[\s\-_]+", "", raw_uhid.strip().upper())
    if not cleaned:
        raise ValueError("UHID cannot be empty.")
    return cleaned


class MasterPatientReference(models.Model):
    """Canonical patient identity anchored to institutional UHID."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    normalized_uhid = models.CharField(max_length=64, unique=True, db_index=True)
    display_uhid = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["normalized_uhid"]

    def __str__(self) -> str:
        return str(self.display_uhid)

    def save(self, *args: object, **kwargs: object) -> None:
        if not self.display_uhid:
            self.display_uhid = self.normalized_uhid
        self.normalized_uhid = normalize_uhid(self.normalized_uhid or self.display_uhid)
        super().save(*args, **kwargs)  # type: ignore[arg-type]


class PatientAppCrosswalk(models.Model):
    """Links an application-local patient ID to the institutional MasterPatientReference."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application = models.ForeignKey(
        "application_registry.RegisteredApplication",
        on_delete=models.PROTECT,
        related_name="patient_crosswalks",
    )
    local_patient_id = models.CharField(max_length=128)
    master_patient = models.ForeignKey(
        MasterPatientReference,
        on_delete=models.PROTECT,
        related_name="app_crosswalks",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["application", "local_patient_id"],
                name="uniq_app_local_patient_id",
            )
        ]

    def __str__(self) -> str:
        return f"{self.application.app_code}:{self.local_patient_id} -> {self.master_patient}"
