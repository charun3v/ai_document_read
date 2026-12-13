"""Services for longitudinal timelines, lab trends, serial imaging, checklists, summaries, Q&A."""

from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any
from uuid import UUID

from ai_engine.llm.client import InferenceUnavailableError, LLMClient
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied, ValidationError
from schemas.canonical import PresenceState, ReviewStatus

from apps.accounts.roles import can_approve_routine
from apps.audit.services import record_audit_event
from apps.clinical_intelligence.models import (
    ClinicalSummaryDraft,
    CompletenessChecklistConfig,
    LesionMatchStatus,
    LesionTrackingLink,
    SummaryStatus,
)
from apps.documents.models import DocumentPage, PatientIdentityStatus
from apps.extraction.models import ExtractedObservation
from apps.patients.models import MasterPatientReference, normalize_uhid
from apps.review.models import FieldReviewEvent

logger = logging.getLogger(__name__)

BLOCKING_IDENTITY_STATES = {
    PatientIdentityStatus.CONFLICTING_IDENTIFIERS,
    PatientIdentityStatus.CONFIRMED_MISMATCH,
}

DEFAULT_CHECKLISTS: dict[str, list[dict[str, str]]] = {
    "BREAST": [
        {"concept_code": "ONCO.PATH.HISTOLOGY", "label": "Histology"},
        {"concept_code": "ONCO.PATH.GRADE", "label": "Grade"},
        {"concept_code": "ONCO.PATH.MARGINS", "label": "Margin status"},
        {"concept_code": "ONCO.IHC.ER", "label": "ER status"},
        {"concept_code": "ONCO.IHC.PR", "label": "PR status"},
        {"concept_code": "ONCO.IHC.HER2", "label": "HER2 status"},
    ],
    "HEAD_AND_NECK": [
        {"concept_code": "ONCO.PATH.HISTOLOGY", "label": "Histology"},
        {"concept_code": "ONCO.PATH.PRIMARY_SITE", "label": "Primary site"},
        {"concept_code": "ONCO.PATH.PNI", "label": "Perineural invasion (PNI)"},
        {"concept_code": "ONCO.PATH.LVI", "label": "Lymphovascular invasion (LVI)"},
        {"concept_code": "ONCO.PATH.ENE", "label": "Extranodal extension (ENE)"},
        {"concept_code": "ONCO.PATH.MARGINS", "label": "Margin status"},
    ],
    "CNS": [
        {"concept_code": "ONCO.PATH.HISTOLOGY", "label": "Histology"},
        {"concept_code": "ONCO.MOL.CLASSIFICATION", "label": "Molecular classification"},
        {"concept_code": "ONCO.MOL.IDH1", "label": "IDH status"},
        {"concept_code": "ONCO.MOL.ATRX", "label": "ATRX status"},
        {"concept_code": "ONCO.MOL.MGMT", "label": "MGMT methylation"},
    ],
    "PAEDIATRIC": [
        {"concept_code": "ONCO.PATH.HISTOLOGY", "label": "Histology"},
        {"concept_code": "ONCO.PATH.PRIMARY_SITE", "label": "Primary anatomical site"},
        {"concept_code": "ONCO.PATH.LATERALITY", "label": "Laterality"},
        {"concept_code": "ONCO.PATH.MARGINS", "label": "Margin status"},
        {"concept_code": "LOINC:718-7", "label": "Baseline Haemoglobin"},
        {"concept_code": "LOINC:751-8", "label": "Baseline ANC"},
        {"concept_code": "LOINC:2160-0", "label": "Baseline Creatinine"},
    ],
}


def _verified_observations_qs(patient: MasterPatientReference) -> Any:
    return (
        ExtractedObservation.objects.filter(
            master_patient=patient,
            review_status=ReviewStatus.APPROVED.value,
        )
        .exclude(document__identity_status__in=BLOCKING_IDENTITY_STATES)
        .select_related("document", "segment", "segment__document_type")
        .prefetch_related("evidence_items")
    )


def _classify_timeline_category(doc_type_code: str, concept_code: str) -> str:
    if concept_code.startswith("ONCO.CLIN.PRIMARY_DIAGNOSIS") or concept_code.startswith(
        "ONCO.PATH.FINAL_DIAGNOSIS"
    ):
        return "DIAGNOSIS"
    if doc_type_code == "PATH_HISTOPATHOLOGY":
        return "BIOPSY_PATHOLOGY"
    if doc_type_code in {"PATH_IHC", "PATH_MOLECULAR"}:
        return "MOLECULAR_IHC"
    if doc_type_code.startswith("IMG_"):
        return "IMAGING"
    if doc_type_code == "TRT_OPERATIVE_NOTE":
        return "SURGERY"
    if doc_type_code == "TRT_CHEMOTHERAPY":
        return "CHEMOTHERAPY"
    if doc_type_code == "TRT_RADIOTHERAPY":
        return "RADIOTHERAPY"
    if doc_type_code == "TRT_BRACHYTHERAPY":
        return "BRACHYTHERAPY"
    if doc_type_code.startswith("LAB_"):
        return "LAB_INVESTIGATION"
    return "FOLLOW_UP"


def build_patient_timeline(uhid: str) -> dict[str, Any]:
    """Build chronological timeline of verified events without fabricating missing event dates."""
    patient = get_object_or_404(MasterPatientReference, normalized_uhid=normalize_uhid(uhid))
    obs_list = list(_verified_observations_qs(patient))

    # Map latest verification timestamp per observation
    obs_ids = [o.id for o in obs_list]
    ver_dates: dict[UUID, str] = {}
    for ev in FieldReviewEvent.objects.filter(observation_id__in=obs_ids).order_by("created_at"):
        ver_dates[ev.observation_id] = ev.created_at.isoformat()

    events: list[dict[str, Any]] = []
    for obs in obs_list:
        if obs.presence_state == PresenceState.NOT_REPORTED.value:
            continue
        evidence = obs.evidence_items.first()
        # Never substitute upload_timestamp for an unknown clinical event_date
        event_dt = obs.observation_date or obs.segment.report_date
        events.append(
            {
                "observation_id": str(obs.id),
                "category": _classify_timeline_category(
                    obs.segment.document_type.code, obs.concept_code
                ),
                "concept_code": obs.concept_code,
                "value": obs.normalized_value,
                "unit": obs.normalized_unit or obs.raw_unit,
                "event_date": event_dt.isoformat() if event_dt else None,
                "date_status": "REPORTED_CLINICAL_DATE" if event_dt else "EVENT_DATE_UNKNOWN",
                "report_date": (
                    obs.segment.report_date.isoformat() if obs.segment.report_date else None
                ),
                "upload_date": obs.document.upload_timestamp.date().isoformat(),
                "verification_date": ver_dates.get(obs.id),
                "source": {
                    "document_id": str(obs.document_id),
                    "filename": obs.document.auto_display_title or obs.document.original_filename,
                    "page_number": evidence.page_number if evidence else obs.segment.start_page,
                    "exact_quote": evidence.exact_quote if evidence else "",
                },
            }
        )

    events.sort(
        key=lambda e: (e["event_date"] or "9999-12-31", e["upload_date"]),
        reverse=True,
    )
    return {"master_patient_id": patient.display_uhid, "events": events}


def build_lab_trends(uhid: str, *, concept_codes: list[str] | None = None) -> dict[str, Any]:
    """Build longitudinal laboratory trends preserving original units and references."""
    patient = get_object_or_404(MasterPatientReference, normalized_uhid=normalize_uhid(uhid))
    qs = _verified_observations_qs(patient).filter(concept_code__startswith="LOINC:")
    if concept_codes:
        qs = qs.filter(concept_code__in=concept_codes)

    grouped: dict[str, list[dict[str, Any]]] = {}
    for obs in qs.order_by("-observation_date", "-created_at"):
        ev = obs.evidence_items.first()
        entry = {
            "observation_id": str(obs.id),
            "observation_date": obs.observation_date.isoformat() if obs.observation_date else None,
            "date_status": "REPORTED_DATE" if obs.observation_date else "DATE_UNKNOWN",
            "original_value": obs.raw_value,
            "original_unit": obs.raw_unit,
            "standardized_value": obs.normalized_value,
            "standardized_unit": obs.normalized_unit,
            "reference_low": obs.reported_reference_range_low,
            "reference_high": obs.reported_reference_range_high,
            "abnormality_flag": obs.reported_abnormality_flag,
            "document_id": str(obs.document_id),
            "filename": obs.document.auto_display_title or obs.document.original_filename,
            "page_number": ev.page_number if ev else 1,
        }
        grouped.setdefault(obs.concept_code, []).append(entry)

    trends = [
        {
            "concept_code": code,
            "latest_verified": items[0],
            "previous_values": items[1:],
        }
        for code, items in sorted(grouped.items())
    ]
    return {"master_patient_id": patient.display_uhid, "trends": trends}


def confirm_lesion_match(
    *,
    uhid: str,
    baseline_observation_id: UUID,
    followup_observation_id: UUID,
    lesion_label: str,
    match_status: str,
    reviewer_id: str,
    reviewer_role: str,
    notes: str = "",
) -> LesionTrackingLink:
    """Require clinician confirmation before linking serial lesions across imaging reports."""
    if not can_approve_routine(reviewer_role):
        raise PermissionDenied("Only Residents or Consultants may confirm serial lesion links.")

    patient = get_object_or_404(MasterPatientReference, normalized_uhid=normalize_uhid(uhid))
    base_obs = get_object_or_404(
        ExtractedObservation, id=baseline_observation_id, master_patient=patient
    )
    fup_obs = get_object_or_404(
        ExtractedObservation, id=followup_observation_id, master_patient=patient
    )
    if base_obs.id == fup_obs.id:
        raise ValidationError({"followup_observation_id": "Cannot link a lesion to itself."})

    link, _ = LesionTrackingLink.objects.update_or_create(
        baseline_observation=base_obs,
        followup_observation=fup_obs,
        defaults={
            "master_patient": patient,
            "lesion_label": lesion_label,
            "match_status": match_status,
            "confirmed_by": reviewer_id,
            "confirmed_role": reviewer_role,
            "notes": notes,
        },
    )
    record_audit_event(
        action="SERIAL_LESION_MATCH_RECORDED",
        target_type="LesionTrackingLink",
        target_id=link.id,
        actor_type="USER",
        actor_id=reviewer_id,
        actor_role=reviewer_role,
        metadata={"match_status": match_status},
    )
    return link


def build_serial_imaging_comparison(uhid: str) -> dict[str, Any]:
    """Compare verified imaging lesions and surface clinician-confirmed serial links."""
    patient = get_object_or_404(MasterPatientReference, normalized_uhid=normalize_uhid(uhid))
    lesions = list(
        _verified_observations_qs(patient)
        .filter(concept_code="ONCO.IMG.LESION")
        .order_by("observation_date", "created_at")
    )
    links = list(
        LesionTrackingLink.objects.filter(
            master_patient=patient, match_status=LesionMatchStatus.CONFIRMED
        )
    )
    return {
        "master_patient_id": patient.display_uhid,
        "lesions": [
            {
                "observation_id": str(obs.id),
                "examination_date": (
                    obs.observation_date.isoformat() if obs.observation_date else None
                ),
                "modality": obs.segment.document_type.name,
                "lesion_data": obs.normalized_value,
                "document_id": str(obs.document_id),
            }
            for obs in lesions
        ],
        "confirmed_links": [
            {
                "link_id": str(lnk.id),
                "lesion_label": lnk.lesion_label,
                "baseline_observation_id": str(lnk.baseline_observation_id),
                "followup_observation_id": str(lnk.followup_observation_id),
                "confirmed_by": lnk.confirmed_by,
                "notes": lnk.notes,
            }
            for lnk in links
        ],
        "safety_note": (
            "Unlinked lesions require explicit clinical confirmation before serial comparison."
        ),
    }


def evaluate_completeness_checklist(uhid: str, *, disease_site: str) -> dict[str, Any]:
    """Check verified records against configurable disease-specific completeness criteria."""
    patient = get_object_or_404(MasterPatientReference, normalized_uhid=normalize_uhid(uhid))
    site_key = disease_site.strip().upper()
    cfg = (
        CompletenessChecklistConfig.objects.filter(disease_site=site_key, is_active=True)
        .order_by("-created_at")
        .first()
    )
    if cfg is not None:
        required = list(cfg.required_concepts)
        version = cfg.version
    elif site_key in DEFAULT_CHECKLISTS:
        required = DEFAULT_CHECKLISTS[site_key]
        version = "1.0.0-default"
    else:
        raise ValidationError({"disease_site": f"Unknown checklist disease site '{disease_site}'."})

    verified = list(_verified_observations_qs(patient))
    present_codes = {
        o.concept_code
        for o in verified
        if o.presence_state in {PresenceState.PRESENT.value, PresenceState.ABSENT.value}
    }

    items: list[dict[str, Any]] = []
    missing_labels: list[str] = []
    for req in required:
        code = str(req["concept_code"])
        label = str(req["label"])
        found = code in present_codes
        if not found:
            missing_labels.append(label)
        items.append(
            {
                "concept_code": code,
                "label": label,
                "status": "DOCUMENTED_AND_VERIFIED" if found else "MISSING_DOCUMENTATION",
            }
        )

    return {
        "master_patient_id": patient.display_uhid,
        "disease_site": site_key,
        "checklist_version": version,
        "items": items,
        "missing_items": missing_labels,
        "caveat": ("Missing documentation does not imply an investigation was not performed."),
    }


def generate_clinical_summary(
    *,
    uhid: str,
    summary_type: str,
    actor_id: str,
    disease_site: str = "PAEDIATRIC",
) -> ClinicalSummaryDraft:
    """Generate a traceable, clinician-editable summary strictly from verified data."""
    patient = get_object_or_404(MasterPatientReference, normalized_uhid=normalize_uhid(uhid))
    verified = list(_verified_observations_qs(patient).order_by("-observation_date", "-created_at"))

    lines: list[str] = [f"Clinical Summary ({summary_type}) — UHID: {patient.display_uhid}"]
    citations: list[dict[str, Any]] = []
    latest_dt: date | None = None

    for obs in verified:
        if obs.presence_state == PresenceState.NOT_REPORTED.value:
            continue
        if summary_type in {"PREVIOUS_RT", "REIRRADIATION"} and not obs.concept_code.startswith(
            ("ONCO.RT.", "ONCO.BRACHY.")
        ):
            continue
        if obs.observation_date and (latest_dt is None or obs.observation_date > latest_dt):
            latest_dt = obs.observation_date

        ev = obs.evidence_items.first()
        src_name = obs.document.auto_display_title or obs.document.original_filename
        dt_str = obs.observation_date.isoformat() if obs.observation_date else "Date unknown"
        unit_str = f" {obs.normalized_unit}" if obs.normalized_unit else ""
        lines.append(
            f"- {obs.concept_code}: {obs.normalized_value}{unit_str} "
            f"[{dt_str}; Source: {src_name}, p.{ev.page_number if ev else 1}]"
        )
        citations.append(
            {
                "observation_id": str(obs.id),
                "document_id": str(obs.document_id),
                "filename": src_name,
                "page_number": ev.page_number if ev else 1,
                "date": dt_str,
            }
        )

    if len(lines) == 1:
        lines.append("- No verified clinical observations are currently available.")

    checklist = evaluate_completeness_checklist(uhid, disease_site=disease_site)
    conflicts = list(
        patient.documents.filter(identity_status__in=BLOCKING_IDENTITY_STATES).values_list(
            "original_filename", flat=True
        )
    )
    if checklist["missing_items"]:
        lines.append(
            f"Missing Documentation ({disease_site}): {', '.join(checklist['missing_items'])}"
        )
    if conflicts:
        lines.append(f"Unresolved Identity Conflicts: {', '.join(conflicts)}")

    return ClinicalSummaryDraft.objects.create(
        master_patient=patient,
        summary_type=summary_type,
        generated_text="\n".join(lines),
        source_citations=citations,
        missing_items=checklist["missing_items"],
        conflicts=conflicts,
        latest_investigation_date=latest_dt,
        status=SummaryStatus.DRAFT,
        created_by=actor_id,
    )


def update_clinical_summary(
    *,
    summary: ClinicalSummaryDraft,
    edited_text: str,
    finalize: bool,
    reviewer_id: str,
    reviewer_role: str,
) -> ClinicalSummaryDraft:
    """Save clinician edits or finalize a ClinicalSummaryDraft."""
    if finalize and not can_approve_routine(reviewer_role):
        raise PermissionDenied("Only Residents or Consultants may finalize clinical summaries.")
    with transaction.atomic():
        summary.edited_text = edited_text
        if finalize:
            summary.status = SummaryStatus.FINALIZED
            summary.finalized_by = reviewer_id
        summary.save(update_fields=["edited_text", "status", "finalized_by", "updated_at"])
    return summary


def search_patient_documents(
    *,
    uhid: str,
    question: str,
    llm_client: LLMClient | None = None,
    model_identifier: str = "qwen2.5:3b",
) -> dict[str, Any]:
    """Patient-scoped natural-language document search (strictly isolated to UHID)."""
    patient = get_object_or_404(MasterPatientReference, normalized_uhid=normalize_uhid(uhid))
    stop_words = {"what", "was", "the", "is", "were", "when", "which", "did", "does", "for", "with"}
    q_tokens = [
        tok
        for tok in re.findall(r"[a-z0-9\-\/]+", question.lower())
        if len(tok) >= 3 and tok not in stop_words
    ]

    matches: list[dict[str, Any]] = []
    # 1. Search patient's verified observations
    for obs in _verified_observations_qs(patient):
        blob = f"{obs.concept_code} {obs.field_path} {obs.normalized_value}".lower()
        score = sum(1 for tok in q_tokens if tok in blob)
        if score > 0:
            ev = obs.evidence_items.first()
            matches.append(
                {
                    "score": score + 2,  # boost structured verified observations
                    "type": "REPORTED_VERIFIED_FACT",
                    "text": (
                        f"{obs.concept_code}: {obs.normalized_value} {obs.normalized_unit}"
                    ).strip(),
                    "date": obs.observation_date.isoformat() if obs.observation_date else None,
                    "document_id": str(obs.document_id),
                    "filename": obs.document.auto_display_title or obs.document.original_filename,
                    "page_number": ev.page_number if ev else 1,
                }
            )

    # 2. Search patient's own DocumentPage text only (never cross-patient)
    pages = (
        DocumentPage.objects.filter(document__master_patient=patient)
        .exclude(document__identity_status__in=BLOCKING_IDENTITY_STATES)
        .select_related("document")
    )
    for page in pages:
        for line in page.extracted_text.splitlines():
            line_l = line.lower()
            score = sum(1 for tok in q_tokens if tok in line_l)
            if score > 0:
                matches.append(
                    {
                        "score": score,
                        "type": "REPORTED_DOCUMENT_TEXT",
                        "text": line.strip(),
                        "date": None,
                        "document_id": str(page.document_id),
                        "filename": (
                            page.document.auto_display_title or page.document.original_filename
                        ),
                        "page_number": page.page_number,
                    }
                )

    matches.sort(key=lambda m: m["score"], reverse=True)
    top = matches[:5]

    if not top:
        return {
            "master_patient_id": patient.display_uhid,
            "question": question,
            "found": False,
            "answer": "Not found in the available authorized records for this patient.",
            "citations": [],
        }

    synthesized = "; ".join(f"{m['text']} [{m['filename']}, p.{m['page_number']}]" for m in top[:3])
    if llm_client is not None:
        context_block = "\n".join(
            f"[{m['filename']} p.{m['page_number']}] {m['text']}" for m in top
        )
        try:
            res = llm_client.extract_structured(
                model=model_identifier,
                system_prompt=(
                    "Answer the clinical question concisely using ONLY the provided snippets. "
                    'Return JSON {"answer": "..."}. Do not invent facts.'
                ),
                document_text=f"Question: {question}\nSnippets:\n{context_block}",
                json_schema={
                    "type": "object",
                    "properties": {"answer": {"type": "string"}},
                    "required": ["answer"],
                },
            )
            if res.get("answer"):
                synthesized = str(res["answer"])
        except (InferenceUnavailableError, Exception) as exc:
            logger.debug("Search LLM synthesis skipped: %s", type(exc).__name__)

    return {
        "master_patient_id": patient.display_uhid,
        "question": question,
        "found": True,
        "answer": synthesized,
        "citations": top,
    }
