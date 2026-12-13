"""Integration tests for Phase 8 LIS/HL7 ingestion, FHIR R4 export, staging, analytics, and KB."""

from __future__ import annotations

import json
from datetime import timedelta
from uuid import uuid4

import pytest
from apps.application_registry.models import RegisteredApplication
from apps.classification.models import DocumentSegment
from apps.classification.taxonomy import ensure_default_document_types
from apps.documents.models import SourceDocument
from apps.extraction.models import (
    ExtractedObservation,
    ExtractionRun,
    ExtractionSchemaVersion,
)
from apps.patients.models import MasterPatientReference
from apps.review.models import FieldReviewEvent, ReviewSession
from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone
from rest_framework.test import APIClient

from tests.helpers import build_auth_headers


@pytest.mark.django_db
def test_lis_hl7_ingestion_fhir_r4_bundle_and_staging_separation() -> None:
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "phase8-fhir-test-secret-minimum-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    uhid = "RC-2026-850"
    hl7_msg = (
        "MSH|^~\\&|LIS|HOSP|AICDIS|HOSP|202611201030||ORU^R01|MSG1|P|2.5\n"
        f"PID|1||{uhid}||Master Test||20200501|M\n"
        "OBR|1|ORD1|ACC1|CBC^Complete Blood Count|||20261120\n"
        "OBX|1|NM|718-7^Haemoglobin||10.8|g/dL|11.5-13.5|L|||F\n"
        "OBX|2|NM|2160-0^Creatinine||0.5|mg/dL|0.3-0.7|N|||F\n"
    )
    ing_body = json.dumps({"source_message_id": "msg-850", "raw_hl7": hl7_msg}).encode("utf-8")
    ing_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/ingest/lis-oru/",
        body_bytes=ing_body,
        actor_id="lis-svc",
        actor_role="DATA_ENTRY",
    )
    client = APIClient()
    ing_resp = client.post(
        "/api/v1/ingest/lis-oru/", data=ing_body, content_type="application/json", **ing_headers
    )
    assert ing_resp.status_code == 201
    assert ing_resp.json()["observations_created"] == 2

    # Mark ingested observations + a reported pTNM as verified for FHIR export & staging test
    ExtractedObservation.objects.update(review_status="APPROVED")
    taxonomy = ensure_default_document_types()
    patient = MasterPatientReference.objects.get(normalized_uhid="RC2026850")
    doc = SourceDocument.objects.filter(master_patient=patient).first()
    assert doc is not None
    seg = DocumentSegment.objects.filter(document=doc).first()
    assert seg is not None
    path_schema, _ = ExtractionSchemaVersion.objects.get_or_create(
        schema_code="pathology.histopathology.v1",
        version="1.0.0",
        defaults={"document_type": taxonomy["PATH_HISTOPATHOLOGY"]},
    )
    run = ExtractionRun.objects.create(segment=seg, schema_version=path_schema)
    ExtractedObservation.objects.create(
        extraction_run=run,
        document=doc,
        segment=seg,
        master_patient=patient,
        concept_code="ONCO.PATH.REPORTED_PTNM",
        field_path="specimens[0].reported_ptnm",
        presence_state="PRESENT",
        raw_value="pT2N0",
        normalized_value="pT2N0",
        review_status="APPROVED",
    )

    fhir_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/patients/{uhid}/fhir-bundle/",
        actor_role="RESIDENT",
    )
    fhir_resp = client.get(f"/api/v1/patients/{uhid}/fhir-bundle/", **fhir_headers)
    assert fhir_resp.status_code == 200
    bundle = fhir_resp.json()
    assert bundle["resourceType"] == "Bundle"
    resource_types = {e["resource"]["resourceType"] for e in bundle["entry"]}
    assert {"DocumentReference", "Observation", "Provenance", "AuditEvent"}.issubset(resource_types)

    stg_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/patients/{uhid}/staging-proposal/",
        actor_role="RESIDENT",
    )
    stg = client.get(f"/api/v1/patients/{uhid}/staging-proposal/", **stg_headers).json()
    assert stg["reported_stage"] == "pT2N0"
    assert stg["human_confirmed_stage"] is None
    assert stg["requires_clinician_confirmation"] is True


@pytest.mark.django_db
def test_correction_analytics_and_versioned_guideline_kb() -> None:
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "phase8-admin-test-secret-min-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    taxonomy = ensure_default_document_types()
    patient = MasterPatientReference.objects.create(
        normalized_uhid="RC2026860", display_uhid="RC-2026-860"
    )
    doc = SourceDocument.objects.create(
        application=app,
        master_patient=patient,
        source_doc_id="an-1",
        sha256_hash="d" * 64,
        original_filename="cbc.pdf",
        mime_type="application/pdf",
        page_count=1,
        uploader_id="n-1",
        uploader_role="NURSING",
        upload_timestamp=timezone.now(),
    )
    seg = DocumentSegment.objects.create(document=doc, document_type=taxonomy["LAB_CBC"])
    schema_ver, _ = ExtractionSchemaVersion.objects.get_or_create(
        schema_code="lab.cbc.v1",
        version="1.0.0",
        defaults={"document_type": taxonomy["LAB_CBC"]},
    )
    run = ExtractionRun.objects.create(segment=seg, schema_version=schema_ver)
    obs = ExtractedObservation.objects.create(
        extraction_run=run,
        document=doc,
        segment=seg,
        master_patient=patient,
        concept_code="LOINC:718-7",
        field_path="observations[0].haemoglobin",
        presence_state="PRESENT",
        raw_value=85.0,
        normalized_value=8.5,
    )
    sess = ReviewSession.objects.create(
        segment=seg,
        application=app,
        reviewer_id="res-1",
        reviewer_role="RESIDENT",
        lock_expires_at=timezone.now() + timedelta(minutes=15),
    )
    FieldReviewEvent.objects.create(
        review_session=sess,
        observation=obs,
        action="EDIT",
        original_value=85.0,
        corrected_value=8.5,
        final_value=8.5,
        reviewer_id="res-1",
        reviewer_role="RESIDENT",
        idempotency_key=str(uuid4()),
    )

    client = APIClient()

    # Resident blocked from admin correction analytics -> 403
    res_h = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path="/api/v1/admin/correction-analytics/",
        actor_role="RESIDENT",
    )
    assert client.get("/api/v1/admin/correction-analytics/", **res_h).status_code == 403

    # Admin accesses PHI-free analytics -> 200
    adm_h = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path="/api/v1/admin/correction-analytics/",
        actor_role="ADMIN",
    )
    an = client.get("/api/v1/admin/correction-analytics/", **adm_h).json()
    assert an["total_review_events"] == 1
    assert an["correction_rate_percent"] == 100.0
    assert "RC-2026-860" not in json.dumps(an)

    # Create & activate guideline KB entry, query it, then roll it back safely
    g_body = json.dumps(
        {
            "slug": "siop-wilms-rt",
            "title": "SIOP Paediatric Renal Tumour Radiotherapy Protocol",
            "version": "2026.1",
            "source_attribution": "SIOP Umbrella Protocol",
            "effective_date": "2026-01-01",
            "content_text": "Flank irradiation 10.8 Gy for stage III favourable histology Wilms.",
            "activate": True,
        }
    ).encode("utf-8")
    g_h = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/admin/guidelines/",
        body_bytes=g_body,
        actor_role="ADMIN",
    )
    g_resp = client.post(
        "/api/v1/admin/guidelines/", data=g_body, content_type="application/json", **g_h
    )
    assert g_resp.status_code == 201
    gid = g_resp.json()["guideline_id"]

    gq_h = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path="/api/v1/admin/guidelines/",
        actor_role="RESIDENT",
    )
    assert len(client.get("/api/v1/admin/guidelines/?q=Wilms", **gq_h).json()["results"]) == 1

    rb_h = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path=f"/api/v1/admin/guidelines/{gid}/rollback/",
        body_bytes=b"",
        actor_role="ADMIN",
    )
    rb_resp = client.post(f"/api/v1/admin/guidelines/{gid}/rollback/", **rb_h)
    assert rb_resp.status_code == 200
    assert rb_resp.json()["lifecycle_state"] == "ROLLED_BACK"
    assert len(client.get("/api/v1/admin/guidelines/?q=Wilms", **gq_h).json()["results"]) == 0

    # Admin web dashboard renders cleanly for superuser/consultant
    web = Client()
    web.force_login(User.objects.create_superuser(username="admin_ui", password="pw"))
    assert web.get("/review/admin/analytics/").status_code == 200
