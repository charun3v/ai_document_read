"""Version-controlled clinical reference guidelines (isolated from patient extraction)."""

from __future__ import annotations

import uuid

from django.db import models


class GuidelineLifecycleState(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    TESTING = "TESTING", "Testing"
    APPROVED = "APPROVED", "Approved"
    ACTIVE = "ACTIVE", "Active"
    ROLLED_BACK = "ROLLED_BACK", "Rolled back"
    ARCHIVED = "ARCHIVED", "Archived"


class ClinicalGuidelineDocument(models.Model):
    """Versioned reference guidelines/staging manuals separate from patient documents."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=96)
    title = models.CharField(max_length=255)
    version = models.CharField(max_length=32)
    source_attribution = models.CharField(max_length=255)
    effective_date = models.DateField()
    lifecycle_state = models.CharField(
        max_length=24,
        choices=GuidelineLifecycleState.choices,
        default=GuidelineLifecycleState.DRAFT,
        db_index=True,
    )
    content_text = models.TextField()
    checksum_sha256 = models.CharField(max_length=64)
    approved_by = models.CharField(max_length=128, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["slug", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["slug", "version"],
                name="uniq_guideline_slug_version",
            )
        ]

    def __str__(self) -> str:
        return f"{self.title} v{self.version} ({self.lifecycle_state})"
