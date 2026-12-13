"""Integration tests for Phase 2 extraction pipeline and REST endpoints."""

from __future__ import annotations

import base64
import json
from typing import Any

import pytest
from ai_engine.llm.client import InferenceUnavailableError
from apps.application_registry.models import RegisteredApplication
from apps.documents.models import DocumentPage, SourceDocument
from apps.extraction.services import run_phase2_extraction
from apps.patients.models import MasterPatientReference
from django.utils import timezone
from rest_framework.test import APIClient

from tests.helpers import build_auth_headers, build_minimal_text_pdf


class _StubCTLLM:
    def extract_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        document_text: str,
        json_schema: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "modality": "CT",
            "anatomical_region": "Thorax and Abdomen",
            "contrast_used": True,
            "lesions": [
                {
                    "lesion_identifier": "L1",
                    "anatomical_location": "Left Kidney",
                    "laterality": "LEFT",
                    "dimensions_mm": [78.0, 64.0],
                    "certainty": "CONFIRMED",
                    "invasion_notes": "Renal vein patent",
                },
                {
                    "lesion_identifier": "L2",
                    "anatomical_location": "Right Lower Lobe",
                    "laterality": "RIGHT",
                    "dimensions_mm": [4.0],
                    "certainty": "SUSPECTED",
                },
            ],
            "impression": "Left renal mass with indeterminate 4 mm RLL nodule.",
        }


class _OfflineLLM:
    def extract_structured(self, **kwargs: Any) -> dict[str, Any]:
        raise InferenceUnavailableError("Ollama offline")


@pytest.mark.django_db
def test_end_to_end_cbc_extraction_segments_and_available_extractions() -> None:
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "phase2-cbc-e2e-secret-minimum-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    pdf_bytes = build_minimal_text_pdf(
        [
            "Complete Blood Count",
            "Patient Name: Master Rohan Das",
            "UHID: RC2026777",
            "Haemoglobin: 10.4 g/dL",
            "Platelets: 210 10^3/uL",
        ]
    )
    body = json.dumps(
        {
            "source_doc_id": "cbc-e2e-1",
            "master_patient_id": "RC-2026-777",
            "patient_context": {"full_name": "Rohan Das", "sex": "M"},
            "original_filename": "rohan_cbc.pdf",
            "upload_timestamp": timezone.now().isoformat(),
            "uploader_id": "nurse-2",
            "uploader_role": "NURSING",
            "processing_mode": "AUTO",
            "file_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        }
    ).encode("utf-8")
    headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/documents/register/",
        body_bytes=body,
        actor_role="NURSING",
    )
    client = APIClient()
    resp = client.post(
        "/api/v1/documents/register/",
        data=body,
        content_type="application/json",
        **headers,
    )
    assert resp.status_code == 201
    doc_id = resp.json()["document_id"]

    # Segments endpoint
    seg_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/documents/{doc_id}/segments/",
        actor_role="RESIDENT",
    )
    seg_resp = client.get(f"/api/v1/documents/{doc_id}/segments/", **seg_headers)
    assert seg_resp.status_code == 200
    assert seg_resp.json()["segments"][0]["document_type"] == "LAB_CBC"

    # Extractions endpoint with real bbox coordinates
    ext_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/documents/{doc_id}/extractions/",
        actor_role="RESIDENT",
    )
    ext_resp = client.get(f"/api/v1/documents/{doc_id}/extractions/", **ext_headers)
    assert ext_resp.status_code == 200
    ext_body = ext_resp.json()
    assert ext_body["identity_status"] == "MATCHED"
    assert ext_body["blocked_for_clinical_population"] is False
    hb_obs = next(o for o in ext_body["observations"] if o["concept_code"] == "LOINC:718-7")
    assert hb_obs["normalized_value"] == 10.4
    assert hb_obs["evidence"][0]["bbox"] is not None

    # Available extractions by UHID
    avail_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path="/api/v1/patients/RC2026777/available-extractions/",
        actor_role="RESIDENT",
    )
    avail_resp = client.get(
        "/api/v1/patients/RC2026777/available-extractions/?doc_types=LAB_CBC",
        **avail_headers,
    )
    assert avail_resp.status_code == 200
    assert len(avail_resp.json()["observations"]) >= 2


@pytest.mark.django_db
def test_ct_extraction_and_offline_inference_handling() -> None:
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    app.set_primary_secret("ct-test-secret-minimum-32-bytes-long")
    app.save()
    patient = MasterPatientReference.objects.create(
        normalized_uhid="RC2026888", display_uhid="RC2026888"
    )
    doc = SourceDocument.objects.create(
        application=app,
        master_patient=patient,
        source_doc_id="ct-1",
        sha256_hash="b" * 64,
        original_filename="ct.pdf",
        mime_type="application/pdf",
        page_count=1,
        uploader_id="res-1",
        uploader_role="RESIDENT",
        upload_timestamp=timezone.now(),
    )
    DocumentPage.objects.create(
        document=doc,
        page_number=1,
        has_embedded_text=True,
        extracted_text=(
            "CT Thorax and Abdomen With Contrast\nUHID: RC2026888\n"
            "Findings: Left Kidney 78 x 64 mm mass. Right Lower Lobe 4 mm indeterminate nodule.\n"
            "Impression: Left renal mass with indeterminate 4 mm RLL nodule."
        ),
        word_boxes=[
            {"text": "Left", "bbox": [100, 200, 140, 220]},
            {"text": "Kidney", "bbox": [145, 200, 200, 220]},
        ],
    )

    # Offline LLM fails gracefully without raising unhandled exception
    offline_run = run_phase2_extraction(doc, llm_client=_OfflineLLM())
    assert offline_run is not None
    assert offline_run.status == "INFERENCE_UNAVAILABLE"

    # Online LLM saves lesions preserving SUSPECTED certainty
    ok_run = run_phase2_extraction(doc, llm_client=_StubCTLLM())
    assert ok_run is not None
    assert ok_run.status == "COMPLETED"
    lesions = list(ok_run.observations.filter(concept_code="ONCO.IMG.LESION"))
    assert len(lesions) == 2
    assert lesions[1].entity_group is not None
    assert lesions[1].entity_group["certainty"] == "SUSPECTED"
