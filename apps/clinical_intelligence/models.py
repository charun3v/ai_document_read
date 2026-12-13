"""Models for clinician-confirmed lesion tracking, checklists, and clinical summaries."""

from __future__ import annotations

import uuid

from django.db import models


class LesionMatchStatus(models.TextChoices):
    UNCONFIRMED = "UNCONFIRMED", "Unconfirmed"
    CONFIRMED = "CONFIRMED", "Clinician confirmed match"
    REJECTED = "REJECTED", "Not the same lesion"


class LesionTrackingLink(models.Model):
    """Explicit clinician-confirmed link between two serial imaging lesion observations."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    master_patient = models.ForeignKey(
        "patients.MasterPatientReference",
        on_delete=models.PROTECT,
        related_name="lesion_links",
    )
    baseline_observation = models.ForeignKey(
        "extraction.ExtractedObservation",
        on_delete=models.CASCADE,
        related_name="serial_followups",
    )
    followup_observation = models.ForeignKey(
        "extraction.ExtractedObservation",
        on_delete=models.CASCADE,
        related_name="serial_baselines",
    )
    lesion_label = models.CharField(max_length=128, blank=True, default="")
    match_status = models.CharField(
        max_length=24, choices=LesionMatchStatus.choices, default=LesionMatchStatus.CONFIRMED
    )
    confirmed_by = models.CharField(max_length=128)
    confirmed_role = models.CharField(max_length=32)
    notes = models.TextField(blank=True, default="")
    confirmed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["baseline_observation", "followup_observation"],
                name="uniq_serial_lesion_link",
            )
        ]

    def __str__(self) -> str:
        return f"LesionLink {self.lesion_label or self.id} ({self.match_status})"


class CompletenessChecklistConfig(models.Model):
    """Version-controlled disease-specific missing-information checklist."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    disease_site = models.CharField(max_length=64, db_index=True)
    version = models.CharField(max_length=32, default="1.0.0")
    required_concepts = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["disease_site", "version"],
                name="uniq_checklist_site_version",
            )
        ]

    def __str__(self) -> str:
        return f"{self.disease_site}@{self.version}"


class SummaryType(models.TextChoices):
    NEW_PATIENT = "NEW_PATIENT", "New Patient Summary"
    MDT = "MDT", "MDT Summary"
    DIAGNOSTIC = "DIAGNOSTIC", "Diagnostic Summary"
    TREATMENT = "TREATMENT", "Treatment Summary"
    FOLLOW_UP = "FOLLOW_UP", "Follow-up Summary"
    REFERRAL = "REFERRAL", "Referral Summary"
    PREVIOUS_RT = "PREVIOUS_RT", "Previous Radiotherapy Summary"
    REIRRADIATION = "REIRRADIATION", "Reirradiation History"


class SummaryStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    FINALIZED = "FINALIZED", "Finalized by clinician"


class ClinicalSummaryDraft(models.Model):
    """Clinician-editable clinical summary generated strictly from verified data."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    master_patient = models.ForeignKey(
        "patients.MasterPatientReference",
        on_delete=models.PROTECT,
        related_name="clinical_summaries",
    )
    summary_type = models.CharField(max_length=32, choices=SummaryType.choices)
    generated_text = models.TextField()
    edited_text = models.TextField(blank=True, default="")
    source_citations = models.JSONField(default=list, blank=True)
    missing_items = models.JSONField(default=list, blank=True)
    conflicts = models.JSONField(default=list, blank=True)
    latest_investigation_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=24, choices=SummaryStatus.choices, default=SummaryStatus.DRAFT
    )
    created_by = models.CharField(max_length=128)
    finalized_by = models.CharField(max_length=128, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.master_patient} — {self.summary_type} ({self.status})"
