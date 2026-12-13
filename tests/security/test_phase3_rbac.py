"""Security and RBAC tests for Phase 3 human-in-the-loop verification."""

from __future__ import annotations

import base64
import json
from typing import Any
from uuid import uuid4

import pytest
from apps.application_registry.models import RegisteredApplication
from apps.classification.models import DocumentSegment
from apps.documents.models import DocumentPage, SourceDocument
from apps.extraction.services import run_phase2_extraction
from apps.patients.models import MasterPatientReference
from apps.review.models import FieldReviewEvent
from django.utils import timezone
from rest_framework.test import APIClient

from tests.helpers import build_auth_headers, build_minimal_text_pdf


class _StubHistLLM:
    def extract_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        document_text: str,
        json_schema: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "specimens": [
                {
                    "specimen_label": "Specimen A",
                    "primary_site": "Kidney",
                    "laterality": "LEFT",
                    "histological_diagnosis": "Wilms tumour",
                    "perineural_invasion": "NOT_REPORTED",
                    "lymphovascular_invasion": "ABSENT",
                    "extranodal_extension": "NOT_APPLICABLE",
                }
            ],
            "final_diagnosis_text": "Wilms tumour",
        }


@pytest.mark.django_db
def test_unauthorized_roles_and_critical_field_gates() -> None:
    """Scenarios 1 & 12: Nursing/Front-desk cannot approve; Resident cannot approve CRITICAL."""
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "phase3-rbac-test-secret-minimum-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    patient = MasterPatientReference.objects.create(
        normalized_uhid="RC2026301", display_uhid="RC2026301"
    )
    doc = SourceDocument.objects.create(
        application=app,
        master_patient=patient,
        source_doc_id="rbac-path-1",
        sha256_hash="c" * 64,
        original_filename="path.pdf",
        mime_type="application/pdf",
        page_count=1,
        uploader_id="fd-1",
        uploader_role="FRONT_DESK",
        upload_timestamp=timezone.now(),
    )
    DocumentPage.objects.create(
        document=doc,
        page_number=1,
        has_embedded_text=True,
        extracted_text=(
            "Histopathology Biopsy Report\nUHID: RC2026301\n"
            "Microscopic Examination: Wilms tumour"
        ),
        word_boxes=[{"text": "Wilms", "bbox": [100, 100, 150, 120]}],
    )
    run = run_phase2_extraction(doc, llm_client=_StubHistLLM())
    assert run is not None
    seg = DocumentSegment.objects.get(document=doc)
    hist_obs = run.observations.get(concept_code="ONCO.PATH.HISTOLOGY")

    client = APIClient()

    # Acquire lock as resident
    lock_body = json.dumps({"segment_id": str(seg.id)}).encode("utf-8")
    lock_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/reviews/lock/",
        body_bytes=lock_body,
        actor_id="res-1",
        actor_role="RESIDENT",
    )
    lock_resp = client.post(
        "/api/v1/reviews/lock/", data=lock_body, content_type="application/json", **lock_headers
    )
    assert lock_resp.status_code == 200
    lock_token = lock_resp.json()["lock_token"]

    # Nursing assistant attempts approval -> 403 Forbidden
    rev_body = json.dumps(
        {
            "segment_id": str(seg.id),
            "lock_token": lock_token,
            "decisions": [{"observation_id": str(hist_obs.id), "action": "ACCEPT"}],
        }
    ).encode("utf-8")
    nurse_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/reviews/",
        body_bytes=rev_body,
        actor_id="nurse-1",
        actor_role="NURSING",
    )
    nurse_headers["HTTP_IDEMPOTENCY_KEY"] = str(uuid4())
    assert (
        client.post(
            "/api/v1/reviews/", data=rev_body, content_type="application/json", **nurse_headers
        ).status_code
        == 403
    )

    # Resident attempts to approve CRITICAL histology -> 403 Forbidden
    res_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/reviews/",
        body_bytes=rev_body,
        actor_id="res-1",
        actor_role="RESIDENT",
    )
    res_headers["HTTP_IDEMPOTENCY_KEY"] = str(uuid4())
    assert (
        client.post(
            "/api/v1/reviews/", data=rev_body, content_type="application/json", **res_headers
        ).status_code
        == 403
    )

    # Handover lock to Consultant -> approves CRITICAL field cleanly
    handover_body = json.dumps({"segment_id": str(seg.id), "force_handover": True}).encode("utf-8")
    cons_lock_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/reviews/lock/",
        body_bytes=handover_body,
        actor_id="cons-1",
        actor_role="CONSULTANT",
    )
    cons_lock_resp = client.post(
        "/api/v1/reviews/lock/",
        data=handover_body,
        content_type="application/json",
        **cons_lock_headers,
    )
    cons_token = cons_lock_resp.json()["lock_token"]

    cons_rev_body = json.dumps(
        {
            "segment_id": str(seg.id),
            "lock_token": cons_token,
            "decisions": [{"observation_id": str(hist_obs.id), "action": "ACCEPT"}],
        }
    ).encode("utf-8")
    cons_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/reviews/",
        body_bytes=cons_rev_body,
        actor_id="cons-1",
        actor_role="CONSULTANT",
    )
    cons_headers["HTTP_IDEMPOTENCY_KEY"] = str(uuid4())
    cons_resp = client.post(
        "/api/v1/reviews/", data=cons_rev_body, content_type="application/json", **cons_headers
    )
    assert cons_resp.status_code == 200
    assert FieldReviewEvent.objects.count() == 1

    # FieldReviewEvent is append-only
    ev = FieldReviewEvent.objects.first()
    assert ev is not None
    with pytest.raises(PermissionError):
        ev.action = "REJECT"
        ev.save()
    with pytest.raises(PermissionError):
        ev.delete()


@pytest.mark.django_db
def test_evidence_page_rejects_missing_or_tampered_token() -> None:
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "phase3-evidence-secret-minimum-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    pdf_bytes = build_minimal_text_pdf(
        ["Complete Blood Count", "UHID: RC2026305", "Haemoglobin: 10.1 g/dL"]
    )
    reg_body = json.dumps(
        {
            "source_doc_id": "ev-doc-1",
            "master_patient_id": "RC2026305",
            "original_filename": "cbc.pdf",
            "upload_timestamp": timezone.now().isoformat(),
            "uploader_id": "fd-1",
            "uploader_role": "FRONT_DESK",
            "processing_mode": "AUTO",
            "file_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        }
    ).encode("utf-8")
    reg_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/documents/register/",
        body_bytes=reg_body,
    )
    client = APIClient()
    doc_id = client.post(
        "/api/v1/documents/register/", data=reg_body, content_type="application/json", **reg_headers
    ).json()["document_id"]

    ev_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/documents/{doc_id}/evidence/",
        actor_role="RESIDENT",
    )
    ev_resp = client.get(f"/api/v1/documents/{doc_id}/evidence/", **ev_headers)
    assert ev_resp.status_code == 200
    page_url = ev_resp.json()["pages"][0]["page_image_url"]

    # Valid signed token serves PNG
    assert client.get(page_url).status_code == 200
    # Missing or tampered token is rejected
    assert client.get(f"/api/v1/documents/{doc_id}/evidence/page/1/").status_code == 401
    assert (
        client.get(f"/api/v1/documents/{doc_id}/evidence/page/1/?token=tampered").status_code == 401
    )
