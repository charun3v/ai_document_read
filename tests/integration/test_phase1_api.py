"""Integration tests for Phase 1 REST APIs, duplicate handling, and offline resilience."""

from __future__ import annotations

import base64
import hashlib
import json
from uuid import uuid4

import pytest
from apps.application_registry.models import RegisteredApplication
from apps.documents.models import DocumentPage, DocumentRelationship, SourceDocument
from django.utils import timezone
from rest_framework.test import APIClient

from tests.helpers import build_auth_headers, build_minimal_text_pdf


@pytest.fixture
def registered_paed_mdt(db: object) -> tuple[RegisteredApplication, str]:
    secret = "paed-mdt-test-secret-minimum-32-bytes"
    app = RegisteredApplication.objects.create(
        app_code="paediatric_mdt", name="Paediatric MDT Database"
    )
    app.set_primary_secret(secret)
    app.save()
    return app, secret


@pytest.mark.django_db
def test_health_endpoint_degrades_gracefully_when_valkey_and_ollama_offline() -> None:
    client = APIClient()
    resp = client.get("/api/v1/health/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["components"]["database"] == "ok"
    assert body["status"] in {"ok", "degraded"}


@pytest.mark.django_db
def test_register_process_duplicate_and_audit_flow(
    registered_paed_mdt: tuple[RegisteredApplication, str],
) -> None:
    _, secret = registered_paed_mdt
    client = APIClient()
    pdf_bytes = build_minimal_text_pdf(
        ["SYNTHETIC PAEDIATRIC CBC", "UHID: RC2026001", "Haemoglobin: 10.4 g/dL"]
    )
    sha = hashlib.sha256(pdf_bytes).hexdigest()
    b64 = base64.b64encode(pdf_bytes).decode("ascii")

    # 1. Front desk registers document (AUTO processing runs eagerly in test settings)
    payload_1 = {
        "source_doc_id": "pmdt-101",
        "master_patient_id": "rc-2026-001",
        "local_patient_id": "42",
        "sha256": sha,
        "original_filename": "cbc_nov.pdf",
        "upload_timestamp": timezone.now().isoformat(),
        "uploader_id": "frontdesk-01",
        "uploader_role": "FRONT_DESK",
        "processing_mode": "AUTO",
        "file_base64": b64,
    }
    body_1 = json.dumps(payload_1).encode("utf-8")
    idem_key = str(uuid4())
    headers_1 = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/documents/register/",
        body_bytes=body_1,
        actor_id="frontdesk-01",
        actor_role="FRONT_DESK",
    )
    headers_1["HTTP_IDEMPOTENCY_KEY"] = idem_key
    resp_1 = client.post(
        "/api/v1/documents/register/",
        data=body_1,
        content_type="application/json",
        **headers_1,
    )
    assert resp_1.status_code == 201
    data_1 = resp_1.json()
    doc_id = data_1["document_id"]
    assert data_1["is_duplicate"] is False
    assert data_1["processing_job_id"] is not None

    # Eager processing extracted page text and bounding boxes
    pages = DocumentPage.objects.filter(document_id=doc_id)
    assert pages.count() == 1
    assert "Haemoglobin" in pages.first().extracted_text  # type: ignore[union-attr]

    # Status endpoint reports simple user-facing label
    status_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/documents/{doc_id}/status/",
        actor_role="RESIDENT",
    )
    status_resp = client.get(f"/api/v1/documents/{doc_id}/status/", **status_headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["processing_status"] == "COMPLETED"
    assert status_resp.json()["user_label"] == "Ready for review"

    # 2. Idempotency replay returns 200 without duplicating SourceDocument
    resp_idem = client.post(
        "/api/v1/documents/register/",
        data=body_1,
        content_type="application/json",
        **headers_1,
    )
    assert resp_idem.status_code == 200
    assert resp_idem.json()["document_id"] == doc_id

    # 3. Scenario 7: Same file uploaded under a different filename detects exact duplicate
    payload_2 = dict(payload_1)
    payload_2["source_doc_id"] = "pmdt-102"
    payload_2["original_filename"] = "renamed_cbc_scan.pdf"
    body_2 = json.dumps(payload_2).encode("utf-8")
    headers_2 = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/documents/register/",
        body_bytes=body_2,
    )
    resp_2 = client.post(
        "/api/v1/documents/register/",
        data=body_2,
        content_type="application/json",
        **headers_2,
    )
    assert resp_2.status_code == 201
    data_2 = resp_2.json()
    assert data_2["is_duplicate"] is True
    assert data_2["duplicate_of_document_id"] == doc_id
    assert data_2["processing_job_id"] is None
    assert SourceDocument.objects.count() == 2
    assert DocumentRelationship.objects.count() == 1

    # 4. Audit endpoint returns immutable chronological events
    audit_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/documents/{doc_id}/audit/",
        actor_role="CONSULTANT",
    )
    audit_resp = client.get(f"/api/v1/documents/{doc_id}/audit/", **audit_headers)
    assert audit_resp.status_code == 200
    actions = [ev["action"] for ev in audit_resp.json()["events"]]
    assert "DOCUMENT_REGISTERED" in actions
    assert "PROCESSING_COMPLETED" in actions


@pytest.mark.django_db
def test_register_succeeds_even_when_broker_unavailable(
    registered_paed_mdt: tuple[RegisteredApplication, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If Celery/Valkey is down, document registration still succeeds and marks job PENDING."""
    _, secret = registered_paed_mdt

    def _broken_delay(*args: object, **kwargs: object) -> None:
        raise ConnectionError("Valkey offline")

    monkeypatch.setattr("apps.processing.views.process_document_task.apply_async", _broken_delay)

    pdf_bytes = build_minimal_text_pdf(["UHID: RC2026999", "Renal Function"])
    body = json.dumps(
        {
            "source_doc_id": "pmdt-offline-1",
            "master_patient_id": "RC-2026-999",
            "original_filename": "rft.pdf",
            "upload_timestamp": timezone.now().isoformat(),
            "uploader_id": "nurse-01",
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
        actor_id="nurse-01",
        actor_role="NURSING",
    )
    resp = APIClient().post(
        "/api/v1/documents/register/",
        data=body,
        content_type="application/json",
        **headers,
    )
    assert resp.status_code == 201
    doc_id = resp.json()["document_id"]
    assert resp.json()["user_label"] == "Uploaded"

    status_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/documents/{doc_id}/status/",
    )
    status_resp = APIClient().get(f"/api/v1/documents/{doc_id}/status/", **status_headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["processing_status"] == "PENDING"
