"""Integration tests for Phase 5 Scenario 9, split/merge/reclassify, bulk upload, and widget."""

from __future__ import annotations

import base64
import json
from uuid import uuid4

import pytest
from apps.application_registry.models import RegisteredApplication
from apps.classification.models import ClassificationStatus, DocumentSegment
from apps.documents.models import DocumentRelationship, RelationshipType, SourceDocument
from apps.extraction.models import ExtractedObservation
from django.contrib.auth.models import User
from django.template import Context, Template
from django.test import Client
from django.utils import timezone
from rest_framework.test import APIClient

from tests.helpers import build_auth_headers, build_minimal_text_pdf, build_multi_page_text_pdf


@pytest.mark.django_db
def test_scenario_9_multi_report_pdf_segmentation_and_manual_split_merge() -> None:
    """Scenario 9: Combined PDF splits into separate segments + user can merge/split/reclassify."""
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "phase5-seg-test-secret-minimum-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    multi_pdf = build_multi_page_text_pdf(
        [
            ["Complete Blood Count", "UHID: RC2026901", "Haemoglobin: 10.5 g/dL", "Platelets: 220"],
            [
                "Renal Function Panel",
                "UHID: RC2026901",
                "Creatinine: 0.6 mg/dL",
                "Urea: 16 mg/dL",
                "Sodium: 139 mmol/L",
            ],
            [
                "CT Thorax With Contrast",
                "UHID: RC2026901",
                "Findings: Clear lungs",
                "Impression: Normal",
            ],
        ]
    )
    reg_body = json.dumps(
        {
            "source_doc_id": "multi-901",
            "master_patient_id": "RC-2026-901",
            "original_filename": "combined_patient_packet.pdf",
            "is_external_institution": True,
            "upload_timestamp": timezone.now().isoformat(),
            "uploader_id": "fd-1",
            "uploader_role": "FRONT_DESK",
            "processing_mode": "AUTO",
            "file_base64": base64.b64encode(multi_pdf).decode("ascii"),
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
    reg_resp = client.post(
        "/api/v1/documents/register/", data=reg_body, content_type="application/json", **reg_headers
    )
    assert reg_resp.status_code == 201
    doc_id = reg_resp.json()["document_id"]
    assert "Combined Clinical Record" in reg_resp.json()["auto_display_title"]

    # Verify 3 segments created (CBC p.1, Renal p.2, CT p.3)
    seg_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/documents/{doc_id}/segments/",
        actor_role="RESIDENT",
    )
    segs = client.get(f"/api/v1/documents/{doc_id}/segments/", **seg_headers).json()["segments"]
    assert [s["document_type"] for s in segs] == [
        "LAB_CBC",
        "LAB_RENAL_BIOCHEM",
        "IMG_CT_REPORT",
    ]

    # Deterministic extractions created for both CBC and Renal segments independently
    assert ExtractedObservation.objects.filter(
        document_id=doc_id, concept_code="LOINC:718-7"
    ).exists()
    assert ExtractedObservation.objects.filter(
        document_id=doc_id, concept_code="LOINC:2160-0"
    ).exists()

    # Manual merge of segments 1 & 2, then manual split back at page 1
    merge_body = json.dumps(
        {
            "segment_ids": [segs[0]["segment_id"], segs[1]["segment_id"]],
            "merged_doc_type": "LAB_CBC",
        }
    ).encode("utf-8")
    merge_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path=f"/api/v1/documents/{doc_id}/segments/merge/",
        body_bytes=merge_body,
        actor_role="RESIDENT",
    )
    merge_resp = client.post(
        f"/api/v1/documents/{doc_id}/segments/merge/",
        data=merge_body,
        content_type="application/json",
        **merge_headers,
    )
    assert merge_resp.status_code == 200
    merged_seg = merge_resp.json()["segment"]
    assert merged_seg["start_page"] == 1 and merged_seg["end_page"] == 2
    assert merged_seg["classification_status"] == ClassificationStatus.MANUAL_CORRECTED

    # Split back after page 1 into LAB_CBC + LAB_RENAL_BIOCHEM
    split_body = json.dumps(
        {
            "segment_id": merged_seg["segment_id"],
            "split_after_page": 1,
            "first_doc_type": "LAB_CBC",
            "second_doc_type": "LAB_RENAL_BIOCHEM",
        }
    ).encode("utf-8")
    split_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path=f"/api/v1/documents/{doc_id}/segments/split/",
        body_bytes=split_body,
        actor_role="RESIDENT",
    )
    split_resp = client.post(
        f"/api/v1/documents/{doc_id}/segments/split/",
        data=split_body,
        content_type="application/json",
        **split_headers,
    )
    assert split_resp.status_code == 200
    assert len(split_resp.json()["segments"]) == 2

    # Manual reclassification via PATCH
    target_seg_id = split_resp.json()["segments"][1]["segment_id"]
    patch_body = json.dumps(
        {"document_type": "LAB_RENAL_BIOCHEM", "reporting_institution": "AIIMS"}
    ).encode("utf-8")
    patch_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="PATCH",
        path=f"/api/v1/documents/{doc_id}/segments/{target_seg_id}/",
        body_bytes=patch_body,
        actor_role="RESIDENT",
    )
    patch_resp = client.patch(
        f"/api/v1/documents/{doc_id}/segments/{target_seg_id}/",
        data=patch_body,
        content_type="application/json",
        **patch_headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["segment"]["reporting_institution"] == "AIIMS"

    # UI segment editor renders cleanly for staff
    web = Client()
    web.force_login(User.objects.create_user(username="res_ui", password="pw", is_staff=True))
    assert web.get(f"/review/documents/{doc_id}/segments/").status_code == 200


@pytest.mark.django_db
def test_bulk_upload_rescan_duplicate_and_upload_widget() -> None:
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "phase5-bulk-test-secret-minimum-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    pdf1 = build_minimal_text_pdf(
        ["Complete Blood Count", "UHID: RC2026950", "Haemoglobin: 11.4 g/dL"]
    )
    # Slightly different PDF bytes (extra whitespace in text) -> same normalized_text_hash!
    pdf2 = build_minimal_text_pdf(
        ["Complete  Blood  Count", "UHID: RC2026950", "Haemoglobin:  11.4  g/dL"]
    )

    bulk_body = json.dumps(
        {
            "documents": [
                {
                    "source_doc_id": f"bulk-{uuid4()}",
                    "master_patient_id": "RC-2026-950",
                    "original_filename": "scan1.pdf",
                    "upload_timestamp": timezone.now().isoformat(),
                    "uploader_id": "fd-2",
                    "uploader_role": "FRONT_DESK",
                    "file_base64": base64.b64encode(pdf1).decode("ascii"),
                },
                {
                    "source_doc_id": f"bulk-{uuid4()}",
                    "master_patient_id": "RC-2026-950",
                    "original_filename": "rescan_scan2.pdf",
                    "upload_timestamp": timezone.now().isoformat(),
                    "uploader_id": "fd-2",
                    "uploader_role": "FRONT_DESK",
                    "file_base64": base64.b64encode(pdf2).decode("ascii"),
                },
            ]
        }
    ).encode("utf-8")
    headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/documents/register-bulk/",
        body_bytes=bulk_body,
    )
    resp = APIClient().post(
        "/api/v1/documents/register-bulk/",
        data=bulk_body,
        content_type="application/json",
        **headers,
    )
    assert resp.status_code == 201
    assert resp.json()["succeeded"] == 2
    assert SourceDocument.objects.count() == 2
    assert DocumentSegment.objects.count() == 2
    assert DocumentRelationship.objects.filter(
        relationship_type=RelationshipType.RESCANNED_DUPLICATE
    ).exists()

    # Upload widget template tag renders drag-drop + camera capture
    tpl = Template(
        "{% load aicdis_tags %}{% aicdis_upload_widget "
        'patient_uhid="RC-2026-950" upload_url="/up/" %}'
    )
    html = tpl.render(Context({}))
    assert 'capture="environment"' in html
    assert "aicdisDropzone" in html
