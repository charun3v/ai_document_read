"""Deterministic separation of document extraction vs staging calculation (Section 36)."""

from __future__ import annotations

from typing import Any

from django.shortcuts import get_object_or_404
from schemas.canonical import ReviewStatus

from apps.extraction.models import ExtractedObservation
from apps.patients.models import MasterPatientReference, normalize_uhid


def compute_staging_proposal(
    *,
    uhid: str,
    staging_system: str = "AJCC",
    staging_edition: str = "8th",
) -> dict[str, Any]:
    """Keep extracted variables separate from deterministic staging rules."""
    patient = get_object_or_404(MasterPatientReference, normalized_uhid=normalize_uhid(uhid))
    verified = list(
        ExtractedObservation.objects.filter(
            master_patient=patient, review_status=ReviewStatus.APPROVED.value
        ).order_by("-observation_date", "-created_at")
    )
    by_code = {o.concept_code: o for o in verified}

    reported_obs = by_code.get("ONCO.PATH.REPORTED_PTNM")
    reported_stage = str(reported_obs.normalized_value) if reported_obs else None

    # Example deterministic rule check without silently overwriting reported stage
    calculated_proposed: str | None = None
    if reported_stage:
        calculated_proposed = reported_stage
    elif "ONCO.PATH.PRIMARY_SITE" in by_code and "ONCO.PATH.HISTOLOGY" in by_code:
        calculated_proposed = "INSUFFICIENT_STAGING_VARIABLES_FOR_CALCULATION"

    return {
        "master_patient_id": patient.display_uhid,
        "staging_system": staging_system,
        "staging_edition": staging_edition,
        "reported_stage": reported_stage,
        "calculated_proposed_stage": calculated_proposed,
        "human_confirmed_stage": None,
        "requires_clinician_confirmation": True,
    }
