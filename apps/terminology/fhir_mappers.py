"""HL7 FHIR R4 Bundle mapper for verified clinical documents and observations."""

from __future__ import annotations

from typing import Any

from django.shortcuts import get_object_or_404
from schemas.canonical import ReviewStatus

from apps.audit.models import AuditLog
from apps.documents.models import PatientIdentityStatus
from apps.extraction.models import ExtractedObservation
from apps.patients.models import MasterPatientReference, normalize_uhid

BLOCKING_IDENTITY_STATES = {
    PatientIdentityStatus.CONFLICTING_IDENTIFIERS,
    PatientIdentityStatus.CONFIRMED_MISMATCH,
}


def build_fhir_r4_bundle(uhid: str) -> dict[str, Any]:
    """Export verified clinical data for a patient as an HL7 FHIR R4 collection Bundle."""
    patient = get_object_or_404(MasterPatientReference, normalized_uhid=normalize_uhid(uhid))
    patient_ref = f"Patient/{patient.id}"
    entries: list[dict[str, Any]] = []

    docs = list(
        patient.documents.exclude(identity_status__in=BLOCKING_IDENTITY_STATES).order_by(
            "-created_at"
        )
    )
    for doc in docs:
        entries.append(
            {
                "resource": {
                    "resourceType": "DocumentReference",
                    "id": str(doc.id),
                    "status": "current",
                    "subject": {"reference": patient_ref, "display": patient.display_uhid},
                    "date": doc.upload_timestamp.isoformat(),
                    "description": doc.auto_display_title or doc.original_filename,
                    "content": [
                        {
                            "attachment": {
                                "contentType": doc.mime_type,
                                "title": doc.original_filename,
                            }
                        }
                    ],
                }
            }
        )

    verified_obs = list(
        ExtractedObservation.objects.filter(
            master_patient=patient,
            review_status=ReviewStatus.APPROVED.value,
        )
        .exclude(document__identity_status__in=BLOCKING_IDENTITY_STATES)
        .select_related("segment__document_type", "document")
    )
    for obs in verified_obs:
        if obs.concept_code.startswith("LOINC:"):
            loinc = obs.concept_code.split(":", 1)[1]
            resource: dict[str, Any] = {
                "resourceType": "Observation",
                "id": str(obs.id),
                "status": "final",
                "code": {"coding": [{"system": "http://loinc.org", "code": loinc}]},
                "subject": {"reference": patient_ref},
                "derivedFrom": [{"reference": f"DocumentReference/{obs.document_id}"}],
            }
            if isinstance(obs.normalized_value, (int, float)):
                resource["valueQuantity"] = {
                    "value": obs.normalized_value,
                    "unit": obs.normalized_unit or obs.raw_unit,
                }
            else:
                resource["valueString"] = str(obs.normalized_value)
            entries.append({"resource": resource})
        elif obs.concept_code in {"ONCO.PATH.FINAL_DIAGNOSIS", "ONCO.CLIN.PRIMARY_DIAGNOSIS"}:
            entries.append(
                {
                    "resource": {
                        "resourceType": "Condition",
                        "id": str(obs.id),
                        "clinicalStatus": {"coding": [{"code": "active"}]},
                        "code": {"text": str(obs.normalized_value)},
                        "subject": {"reference": patient_ref},
                    }
                }
            )
        elif obs.concept_code == "ONCO.SURG.PROCEDURE":
            entries.append(
                {
                    "resource": {
                        "resourceType": "Procedure",
                        "id": str(obs.id),
                        "status": "completed",
                        "code": {"text": str(obs.normalized_value)},
                        "subject": {"reference": patient_ref},
                    }
                }
            )
        elif obs.concept_code == "ONCO.IMG.IMPRESSION":
            entries.append(
                {
                    "resource": {
                        "resourceType": "DiagnosticReport",
                        "id": str(obs.id),
                        "status": "final",
                        "code": {"text": obs.segment.document_type.name},
                        "subject": {"reference": patient_ref},
                        "conclusion": str(obs.normalized_value),
                    }
                }
            )

        entries.append(
            {
                "resource": {
                    "resourceType": "Provenance",
                    "id": f"prov-{obs.id}",
                    "target": [{"reference": f"Observation/{obs.id}"}],
                    "recorded": obs.created_at.isoformat(),
                    "entity": [
                        {
                            "role": "source",
                            "what": {"reference": f"DocumentReference/{obs.document_id}"},
                        }
                    ],
                }
            }
        )

    doc_ids = [str(d.id) for d in docs]
    for ev in AuditLog.objects.filter(target_id__in=doc_ids)[:50]:
        entries.append(
            {
                "resource": {
                    "resourceType": "AuditEvent",
                    "id": str(ev.id),
                    "type": {"code": ev.action},
                    "recorded": ev.created_at.isoformat(),
                    "agent": [{"who": {"display": ev.actor_id}, "requestor": True}],
                }
            }
        )

    return {
        "resourceType": "Bundle",
        "type": "collection",
        "total": len(entries),
        "entry": entries,
    }
