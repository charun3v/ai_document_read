"""Security tests for Phase 1 auth, secret rotation, RBAC, audit immutability, and logging."""

from __future__ import annotations

import base64
import json
import time
from uuid import uuid4

import pytest
from apps.application_registry.models import RegisteredApplication
from apps.audit.models import AuditLog
from apps.audit.services import record_audit_event
from apps.documents.storage import save_artifact_bytes
from config.settings.base import redact_phi_processor
from django.utils import timezone
from rest_framework.test import APIClient

from tests.helpers import build_auth_headers, build_minimal_text_pdf


@pytest.mark.django_db
def test_hmac_tampering_and_expired_timestamp_rejected() -> None:
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "test-super-secret-key-minimum-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    pdf_b64 = base64.b64encode(build_minimal_text_pdf(["CBC Test"])).decode("ascii")
    payload = {
        "source_doc_id": "doc-sec-1",
        "master_patient_id": "UHID-1001",
        "original_filename": "cbc.pdf",
        "upload_timestamp": timezone.now().isoformat(),
        "uploader_id": "fd-1",
        "uploader_role": "FRONT_DESK",
        "file_base64": pdf_b64,
    }
    body = json.dumps(payload).encode("utf-8")

    # Tampered signature rejected
    headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/documents/register/",
        body_bytes=body,
    )
    headers["HTTP_X_SIGNATURE"] = "0" * 64
    client = APIClient()
    resp = client.post(
        "/api/v1/documents/register/",
        data=body,
        content_type="application/json",
        **headers,
    )
    assert resp.status_code == 401

    # Expired timestamp rejected
    expired_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/documents/register/",
        body_bytes=body,
        timestamp=int(time.time()) - 900,
    )
    resp2 = client.post(
        "/api/v1/documents/register/",
        data=body,
        content_type="application/json",
        **expired_headers,
    )
    assert resp2.status_code == 401


@pytest.mark.django_db
def test_dual_secret_rotation_allows_previous_secret_during_grace_window() -> None:
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    old_secret = "old-test-secret-key-at-least-32-bytes"
    new_secret = "new-test-secret-key-at-least-32-bytes"
    app.set_primary_secret(old_secret)
    app.rotate_secret(new_secret, grace_hours=24)
    app.save()

    pdf_b64 = base64.b64encode(build_minimal_text_pdf(["CBC Test"])).decode("ascii")
    payload = {
        "source_doc_id": "doc-rot-1",
        "master_patient_id": "UHID-1002",
        "original_filename": "cbc.pdf",
        "upload_timestamp": timezone.now().isoformat(),
        "uploader_id": "fd-1",
        "uploader_role": "FRONT_DESK",
        "file_base64": pdf_b64,
    }
    body = json.dumps(payload).encode("utf-8")
    headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=old_secret,
        method="POST",
        path="/api/v1/documents/register/",
        body_bytes=body,
    )
    client = APIClient()
    resp = client.post(
        "/api/v1/documents/register/",
        data=body,
        content_type="application/json",
        **headers,
    )
    assert resp.status_code == 201


@pytest.mark.django_db
def test_audit_log_is_append_only() -> None:
    ev = record_audit_event(
        action="DOCUMENT_REGISTERED",
        target_type="SourceDocument",
        target_id=uuid4(),
    )
    with pytest.raises(PermissionError):
        ev.action = "TAMPERED"
        ev.save()
    with pytest.raises(PermissionError):
        ev.delete()


def test_phi_redaction_and_path_traversal_protection() -> None:
    cleaned = redact_phi_processor(
        None,
        "info",
        {"event": "upload", "patient_name": "John Doe", "uhid": "UHID-999", "doc_id": "abc"},
    )
    assert cleaned["patient_name"] == "[REDACTED]"
    assert cleaned["uhid"] == "[REDACTED]"
    assert cleaned["doc_id"] == "abc"

    # save_artifact_bytes strips directory components via Path.name
    rel = save_artifact_bytes(uuid4(), "../../evil.pdf", b"%PDF-1.4\n")
    assert ".." not in rel
    assert AuditLog is not None


@pytest.mark.django_db
def test_admin_role_cannot_register_clinical_documents() -> None:
    """Admins manage configuration; clinical upload roles are restricted."""
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "admin-rbac-test-secret-minimum-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    pdf_b64 = base64.b64encode(build_minimal_text_pdf(["CBC"])).decode("ascii")
    body = json.dumps(
        {
            "source_doc_id": "doc-admin-1",
            "master_patient_id": "UHID-9001",
            "original_filename": "cbc.pdf",
            "upload_timestamp": timezone.now().isoformat(),
            "uploader_id": "admin-1",
            "uploader_role": "ADMIN",
            "file_base64": pdf_b64,
        }
    ).encode("utf-8")
    headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/documents/register/",
        body_bytes=body,
        actor_id="admin-1",
        actor_role="ADMIN",
    )
    resp = APIClient().post(
        "/api/v1/documents/register/",
        data=body,
        content_type="application/json",
        **headers,
    )
    assert resp.status_code == 403
