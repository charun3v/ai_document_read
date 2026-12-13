"""Integration tests for Phase 3 correction, concurrency locks, idempotency, and UI."""

from __future__ import annotations

import base64
import json
from uuid import UUID, uuid4

import pytest
from apps.application_registry.models import RegisteredApplication
from apps.classification.models import DocumentSegment
from apps.extraction.models import ExtractedObservation
from apps.review.models import FieldReviewEvent
from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone
from rest_framework.test import APIClient

from tests.helpers import build_auth_headers, build_minimal_text_pdf


def _register_cbc_doc(
    client: APIClient, secret: str, lines: list[str], uhid: str = "RC2026401"
) -> tuple[str, str]:
    pdf_bytes = build_minimal_text_pdf(lines)
    body = json.dumps(
        {
            "source_doc_id": f"cbc-{uuid4()}",
            "master_patient_id": uhid,
            "original_filename": "cbc.pdf",
            "upload_timestamp": timezone.now().isoformat(),
            "uploader_id": "nurse-1",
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
    resp = client.post(
        "/api/v1/documents/register/", data=body, content_type="application/json", **headers
    )
    assert resp.status_code == 201
    doc_id = resp.json()["document_id"]
    seg = DocumentSegment.objects.get(document_id=doc_id)
    return doc_id, str(seg.id)


@pytest.mark.django_db
def test_correction_idempotency_concurrency_lock_and_worklist() -> None:
    """Scenarios 3, 11, 16: Human correction audit, idempotency replay, concurrent lock conflict."""
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "phase3-int-test-secret-minimum-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    client = APIClient()
    doc_id, seg_id = _register_cbc_doc(
        client,
        secret,
        ["Complete Blood Count", "UHID: RC2026401", "Haemoglobin: 85 g/dL"],
    )
    hb_obs = ExtractedObservation.objects.get(document_id=UUID(doc_id), concept_code="LOINC:718-7")
    assert "IMPLAUSIBLE_HB_G_DL" in hb_obs.validation_flags

    # Resident A acquires lock
    lock_body = json.dumps({"segment_id": seg_id}).encode("utf-8")
    h_a = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/reviews/lock/",
        body_bytes=lock_body,
        actor_id="resident-A",
        actor_role="RESIDENT",
    )
    r_lock_a = client.post(
        "/api/v1/reviews/lock/", data=lock_body, content_type="application/json", **h_a
    )
    assert r_lock_a.status_code == 200
    sess_id = r_lock_a.json()["review_session_id"]
    lock_token = r_lock_a.json()["lock_token"]

    # Scenario 16: Resident B gets 409 Conflict while Resident A holds lock
    h_b = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/reviews/lock/",
        body_bytes=lock_body,
        actor_id="resident-B",
        actor_role="RESIDENT",
    )
    r_lock_b = client.post(
        "/api/v1/reviews/lock/", data=lock_body, content_type="application/json", **h_b
    )
    assert r_lock_b.status_code == 409

    # Draft autosave increments version
    draft_body = json.dumps(
        {"lock_token": lock_token, "expected_version": 1, "draft_state": {"hb": 8.5}}
    ).encode("utf-8")
    h_draft = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="PATCH",
        path=f"/api/v1/reviews/{sess_id}/draft/",
        body_bytes=draft_body,
        actor_id="resident-A",
        actor_role="RESIDENT",
    )
    r_draft = client.patch(
        f"/api/v1/reviews/{sess_id}/draft/",
        data=draft_body,
        content_type="application/json",
        **h_draft,
    )
    assert r_draft.status_code == 200
    assert r_draft.json()["version"] == 2

    # Scenario 3: Resident A corrects Hb 85 -> 8.5 with Idempotency-Key (Scenario 11)
    rev_body = json.dumps(
        {
            "segment_id": seg_id,
            "lock_token": lock_token,
            "decisions": [
                {
                    "observation_id": str(hb_obs.id),
                    "action": "EDIT",
                    "corrected_value": 8.5,
                    "reason": "Decimal point missed on scan",
                }
            ],
        }
    ).encode("utf-8")
    idem = str(uuid4())
    h_rev = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/reviews/",
        body_bytes=rev_body,
        actor_id="resident-A",
        actor_role="RESIDENT",
    )
    h_rev["HTTP_IDEMPOTENCY_KEY"] = idem
    r1 = client.post("/api/v1/reviews/", data=rev_body, content_type="application/json", **h_rev)
    assert r1.status_code == 200
    assert r1.json()["idempotent_replay"] is False

    # Replay same Idempotency-Key -> no duplicate FieldReviewEvent
    r2 = client.post("/api/v1/reviews/", data=rev_body, content_type="application/json", **h_rev)
    assert r2.status_code == 200
    assert r2.json()["idempotent_replay"] is True
    assert FieldReviewEvent.objects.count() == 1
    ev = FieldReviewEvent.objects.first()
    assert ev is not None
    assert ev.original_value == 85.0
    assert ev.final_value == 8.5

    # Worklist API lists Verified status
    h_wl = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path="/api/v1/worklist/",
        actor_role="RESIDENT",
    )
    wl_resp = client.get("/api/v1/worklist/?patient_uhid=RC2026401", **h_wl)
    assert wl_resp.status_code == 200
    assert wl_resp.json()["results"][0]["user_label"] == "Verified"


@pytest.mark.django_db
def test_identity_override_and_split_screen_ui() -> None:
    """Scenario 5 override + split-screen HTML renders without AI technical jargon."""
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "phase3-ui-test-secret-minimum-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    api_client = APIClient()
    doc_id, seg_id = _register_cbc_doc(
        api_client,
        secret,
        ["Complete Blood Count", "UHID: RC-OTHER-999", "Haemoglobin: 10.5 g/dL"],
        uhid="RC2026402",
    )

    # Consultant overrides mismatch with mandatory reason
    ov_body = json.dumps({"reason": "Verified registration typo on lab slip"}).encode("utf-8")
    ov_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path=f"/api/v1/documents/{doc_id}/identity-override/",
        body_bytes=ov_body,
        actor_id="cons-1",
        actor_role="CONSULTANT",
    )
    ov_resp = api_client.post(
        f"/api/v1/documents/{doc_id}/identity-override/",
        data=ov_body,
        content_type="application/json",
        **ov_headers,
    )
    assert ov_resp.status_code == 200
    assert ov_resp.json()["identity_status"] == "MATCHED"

    # Unauthenticated web access redirects to login
    web_client = Client()
    assert web_client.get("/review/worklist/").status_code == 302

    # Authenticated clinician renders worklist & split-screen UI cleanly
    user = User.objects.create_user(username="dr_sharma", password="pw", is_staff=True)
    web_client.force_login(user)

    wl_html = web_client.get("/review/worklist/").content.decode("utf-8")
    assert "RC2026402" in wl_html
    assert "confidence" not in wl_html.lower()

    split_resp = web_client.get(f"/review/segments/{seg_id}/")
    assert split_resp.status_code == 200
    split_html = split_resp.content.decode("utf-8")
    assert "View Source" in split_html
    assert "Approve Routine Section" in split_html
    assert "prompt" not in split_html.lower()
