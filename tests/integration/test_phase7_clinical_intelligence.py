"""Integration tests for Phase 7 timeline, trends, imaging, checklists, summaries, and Q&A."""

from __future__ import annotations

import json
from datetime import date

import pytest
from apps.application_registry.models import RegisteredApplication
from apps.classification.models import DocumentSegment
from apps.classification.taxonomy import ensure_default_document_types
from apps.documents.models import DocumentPage, SourceDocument
from apps.evidence.models import FieldEvidence
from apps.extraction.models import (
    ExtractedObservation,
    ExtractionRun,
    ExtractionSchemaVersion,
)
from apps.patients.models import MasterPatientReference
from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone
from rest_framework.test import APIClient

from tests.helpers import build_auth_headers


def _seed_verified_patient_data(
    app: RegisteredApplication,
    uhid: str,
    *,
    hb_values: list[tuple[date | None, float]],
    rt_dose: float | None = None,
) -> tuple[MasterPatientReference, list[ExtractedObservation]]:
    taxonomy = ensure_default_document_types()
    norm = uhid.replace("-", "").upper()
    patient = MasterPatientReference.objects.create(normalized_uhid=norm, display_uhid=uhid)

    cbc_schema, _ = ExtractionSchemaVersion.objects.get_or_create(
        schema_code="lab.cbc.v1",
        version="1.0.0",
        defaults={"document_type": taxonomy["LAB_CBC"]},
    )
    img_schema, _ = ExtractionSchemaVersion.objects.get_or_create(
        schema_code="imaging.ct_report.v1",
        version="1.0.0",
        defaults={"document_type": taxonomy["IMG_CT_REPORT"]},
    )
    rt_schema, _ = ExtractionSchemaVersion.objects.get_or_create(
        schema_code="treatment.radiotherapy.v1",
        version="1.0.0",
        defaults={"document_type": taxonomy["TRT_RADIOTHERAPY"]},
    )

    created_obs: list[ExtractedObservation] = []

    for idx, (obs_dt, val) in enumerate(hb_values):
        doc = SourceDocument.objects.create(
            application=app,
            master_patient=patient,
            source_doc_id=f"{uhid}-cbc-{idx}",
            sha256_hash=f"{uhid}{idx}".encode().hex().ljust(64, "a")[:64],
            original_filename=f"cbc_{idx}.pdf",
            auto_display_title=f"Complete Blood Count #{idx + 1}",
            mime_type="application/pdf",
            page_count=1,
            uploader_id="nurse-1",
            uploader_role="NURSING",
            upload_timestamp=timezone.now(),
        )
        DocumentPage.objects.create(
            document=doc,
            page_number=1,
            has_embedded_text=True,
            extracted_text=f"Haemoglobin: {val} g/dL",
        )
        seg = DocumentSegment.objects.create(document=doc, document_type=taxonomy["LAB_CBC"])
        run = ExtractionRun.objects.create(segment=seg, schema_version=cbc_schema)
        obs = ExtractedObservation.objects.create(
            extraction_run=run,
            document=doc,
            segment=seg,
            master_patient=patient,
            concept_code="LOINC:718-7",
            field_path="observations[0].haemoglobin",
            presence_state="PRESENT",
            raw_value=val,
            normalized_value=val,
            raw_unit="g/dL",
            normalized_unit="g/dL",
            observation_date=obs_dt,
            review_status="APPROVED",
        )
        FieldEvidence.objects.create(
            observation=obs, page_number=1, exact_quote=f"Haemoglobin: {val} g/dL"
        )
        created_obs.append(obs)

    # Create two serial imaging lesion observations
    for idx, size in enumerate([40.0, 22.0]):
        doc = SourceDocument.objects.create(
            application=app,
            master_patient=patient,
            source_doc_id=f"{uhid}-ct-{idx}",
            sha256_hash=f"{uhid}ct{idx}".encode().hex().ljust(64, "b")[:64],
            original_filename=f"ct_{idx}.pdf",
            mime_type="application/pdf",
            page_count=1,
            uploader_id="res-1",
            uploader_role="RESIDENT",
            upload_timestamp=timezone.now(),
        )
        seg = DocumentSegment.objects.create(document=doc, document_type=taxonomy["IMG_CT_REPORT"])
        run = ExtractionRun.objects.create(segment=seg, schema_version=img_schema)
        obs = ExtractedObservation.objects.create(
            extraction_run=run,
            document=doc,
            segment=seg,
            master_patient=patient,
            concept_code="ONCO.IMG.LESION",
            field_path="lesions[0]",
            presence_state="PRESENT",
            raw_value={"anatomical_location": "Left kidney", "dimensions_mm": [size]},
            normalized_value={"anatomical_location": "Left kidney", "dimensions_mm": [size]},
            observation_date=date(2026, 10 + idx, 15),
            review_status="APPROVED",
        )
        created_obs.append(obs)

    if rt_dose is not None:
        doc = SourceDocument.objects.create(
            application=app,
            master_patient=patient,
            source_doc_id=f"{uhid}-rt",
            sha256_hash=f"{uhid}rt".encode().hex().ljust(64, "c")[:64],
            original_filename="rt_summary.pdf",
            auto_display_title="Radiotherapy Summary",
            mime_type="application/pdf",
            page_count=1,
            uploader_id="cons-1",
            uploader_role="CONSULTANT",
            upload_timestamp=timezone.now(),
        )
        DocumentPage.objects.create(
            document=doc,
            page_number=1,
            has_embedded_text=True,
            extracted_text=f"Delivered dose: {rt_dose} Gy to Craniospinal axis",
        )
        seg = DocumentSegment.objects.create(
            document=doc, document_type=taxonomy["TRT_RADIOTHERAPY"]
        )
        run = ExtractionRun.objects.create(segment=seg, schema_version=rt_schema)
        obs = ExtractedObservation.objects.create(
            extraction_run=run,
            document=doc,
            segment=seg,
            master_patient=patient,
            concept_code="ONCO.RT.DELIVERED_DOSE_GY",
            field_path="courses[0].delivered_dose_gy",
            presence_state="PRESENT",
            raw_value=rt_dose,
            normalized_value=rt_dose,
            raw_unit="Gy",
            normalized_unit="Gy",
            observation_date=date(2026, 11, 20),
            review_status="APPROVED",
        )
        FieldEvidence.objects.create(
            observation=obs, page_number=1, exact_quote=f"Delivered dose: {rt_dose} Gy"
        )
        created_obs.append(obs)

    return patient, created_obs


@pytest.mark.django_db
def test_timeline_trends_serial_imaging_checklist_summary_and_ui() -> None:
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "phase7-ci-test-secret-minimum-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    uhid = "RC-2026-801"
    # Note: one Hb has observation_date=None to verify upload_date is NEVER substituted!
    _, obs_list = _seed_verified_patient_data(
        app,
        uhid,
        hb_values=[(date(2026, 11, 1), 9.2), (None, 10.5)],
        rt_dose=36.0,
    )
    client = APIClient()

    # 1. Timeline distinguishes unknown event date from upload date
    tl_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/patients/{uhid}/timeline/",
        actor_role="RESIDENT",
    )
    tl = client.get(f"/api/v1/patients/{uhid}/timeline/", **tl_headers).json()
    unknown_dt_events = [e for e in tl["events"] if e["date_status"] == "EVENT_DATE_UNKNOWN"]
    assert len(unknown_dt_events) == 1
    assert unknown_dt_events[0]["event_date"] is None

    # 2. Lab trends returns latest_verified + previous_values
    tr_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/patients/{uhid}/lab-trends/",
        actor_role="RESIDENT",
    )
    tr = client.get(f"/api/v1/patients/{uhid}/lab-trends/", **tr_headers).json()
    assert tr["trends"][0]["concept_code"] == "LOINC:718-7"
    assert len(tr["trends"][0]["previous_values"]) == 1

    # 3. Serial imaging comparison requires clinician confirmation for lesion links
    ct_lesions = [o for o in obs_list if o.concept_code == "ONCO.IMG.LESION"]
    link_body = json.dumps(
        {
            "baseline_observation_id": str(ct_lesions[0].id),
            "followup_observation_id": str(ct_lesions[1].id),
            "lesion_label": "Primary Left Renal Mass",
            "match_status": "CONFIRMED",
        }
    ).encode("utf-8")
    link_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path=f"/api/v1/patients/{uhid}/serial-imaging/confirm-match/",
        body_bytes=link_body,
        actor_role="RESIDENT",
    )
    assert (
        client.post(
            f"/api/v1/patients/{uhid}/serial-imaging/confirm-match/",
            data=link_body,
            content_type="application/json",
            **link_headers,
        ).status_code
        == 201
    )

    im_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/patients/{uhid}/serial-imaging/",
        actor_role="RESIDENT",
    )
    im = client.get(f"/api/v1/patients/{uhid}/serial-imaging/", **im_headers).json()
    assert len(im["confirmed_links"]) == 1

    # 4. Missing information checklist returns caveat and missing items
    chk_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="GET",
        path=f"/api/v1/patients/{uhid}/completeness/",
        actor_role="RESIDENT",
    )
    chk = client.get(
        f"/api/v1/patients/{uhid}/completeness/?disease_site=PAEDIATRIC", **chk_headers
    ).json()
    assert "Histology" in chk["missing_items"]
    assert "not performed" in chk["caveat"]

    # 5. Summary generation (PREVIOUS_RT) + clinician edit & finalization
    sum_body = json.dumps({"summary_type": "PREVIOUS_RT"}).encode("utf-8")
    sum_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path=f"/api/v1/patients/{uhid}/summaries/",
        body_bytes=sum_body,
        actor_role="CONSULTANT",
    )
    sum_resp = client.post(
        f"/api/v1/patients/{uhid}/summaries/",
        data=sum_body,
        content_type="application/json",
        **sum_headers,
    )
    assert sum_resp.status_code == 201
    sum_id = sum_resp.json()["summary_id"]
    assert "36.0 Gy" in sum_resp.json()["generated_text"]

    patch_body = json.dumps(
        {"edited_text": "Prior CSI 36.0 Gy verified.", "finalize": True}
    ).encode("utf-8")
    patch_headers = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="PATCH",
        path=f"/api/v1/summaries/{sum_id}/",
        body_bytes=patch_body,
        actor_role="CONSULTANT",
    )
    patch_resp = client.patch(
        f"/api/v1/summaries/{sum_id}/",
        data=patch_body,
        content_type="application/json",
        **patch_headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "FINALIZED"

    # 6. Overview UI (Screen 3)
    web = Client()
    assert web.get(f"/review/patients/{uhid}/overview/").status_code == 302
    web.force_login(User.objects.create_user(username="doc_ui", password="pw", is_staff=True))
    ov_resp = web.get(f"/review/patients/{uhid}/overview/?q=radiotherapy+dose")
    assert ov_resp.status_code == 200
    assert "36.0" in ov_resp.content.decode("utf-8")


@pytest.mark.django_db
def test_patient_document_search_strictly_isolated_between_patients() -> None:
    """Patient A search must NEVER access or leak Patient B records."""
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    secret = "phase7-search-test-secret-min-32-bytes"
    app.set_primary_secret(secret)
    app.save()

    _seed_verified_patient_data(
        app, "RC-2026-A", hb_values=[(date(2026, 11, 1), 11.0)], rt_dose=None
    )
    _seed_verified_patient_data(
        app, "RC-2026-B", hb_values=[(date(2026, 11, 1), 9.0)], rt_dose=54.0
    )

    client = APIClient()

    # Patient A asks about radiotherapy dose -> must report Not found (Patient B's 54 Gy hidden)
    q_body = json.dumps({"question": "What was the previous radiotherapy dose 54 Gy?"}).encode(
        "utf-8"
    )
    q_headers_a = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/patients/RC-2026-A/search/",
        body_bytes=q_body,
        actor_role="RESIDENT",
    )
    res_a = client.post(
        "/api/v1/patients/RC-2026-A/search/",
        data=q_body,
        content_type="application/json",
        **q_headers_a,
    ).json()
    assert res_a["found"] is False
    assert "Not found" in res_a["answer"]

    # Patient B asks the same question -> returns 54.0 Gy with citation
    q_headers_b = build_auth_headers(
        app_code="paediatric_mdt",
        secret=secret,
        method="POST",
        path="/api/v1/patients/RC-2026-B/search/",
        body_bytes=q_body,
        actor_role="RESIDENT",
    )
    res_b = client.post(
        "/api/v1/patients/RC-2026-B/search/",
        data=q_body,
        content_type="application/json",
        **q_headers_b,
    ).json()
    assert res_b["found"] is True
    assert "54.0" in res_b["answer"]
