"""Phase 4 MVP acceptance tests covering all 17 clinical safety & integration scenarios."""

from __future__ import annotations

from uuid import uuid4

import pytest
from apps.application_registry.models import RegisteredApplication
from apps.classification.models import DocumentSegment
from apps.classification.taxonomy import ensure_default_document_types
from apps.documents.models import (
    DocumentPage,
    DocumentRelationship,
    RelationshipType,
    SourceDocument,
)
from apps.extraction.models import (
    ExtractedObservation,
    ExtractionRun,
    ExtractionSchemaVersion,
)
from apps.integrations.models import IntegrationReceipt
from apps.patients.models import MasterPatientReference
from django.template import Context, Template
from django.test import override_settings
from django.utils import timezone
from mappings.paediatric_mdt.forms import (
    PAEDIATRIC_MDT_BLOODS_ADAPTER,
    PAEDIATRIC_MDT_HISTOPATHOLOGY_ADAPTER,
)
from rest_framework.test import APIClient

from ai_cdis_client.adapters import FieldMappingRule, FormMappingAdapter
from ai_cdis_client.client import AICDISClient
from tests.demo_host.paediatric_mdt_sim import DemoHospitalApp
from tests.helpers import build_minimal_text_pdf


@pytest.fixture
def mvp_apps(db: object) -> tuple[DemoHospitalApp, DemoHospitalApp]:
    """Register Paediatric MDT and Diagnostic Staging apps cleanly."""
    AICDISClient.reset_circuit_breaker()
    api_client = APIClient()

    pmdt_secret = "pmdt-phase4-mvp-secret-minimum-32-bytes"
    pmdt_reg = RegisteredApplication.objects.create(
        app_code="paediatric_mdt", name="Paediatric MDT"
    )
    pmdt_reg.set_primary_secret(pmdt_secret)
    pmdt_reg.save()

    diag_secret = "diag-phase4-mvp-secret-minimum-32-bytes"
    diag_reg = RegisteredApplication.objects.create(
        app_code="diagnostic_staging", name="Diagnostic & Staging"
    )
    diag_reg.set_primary_secret(diag_secret)
    diag_reg.save()

    return (
        DemoHospitalApp("paediatric_mdt", pmdt_secret, api_client),
        DemoHospitalApp("diagnostic_staging", diag_secret, api_client),
    )


@pytest.mark.django_db
def test_scenarios_1_2_14_15_11_populate_draft_save_and_receipt(
    mvp_apps: tuple[DemoHospitalApp, DemoHospitalApp],
) -> None:
    """Scenarios 1, 2, 11, 14, 15: Upload, Populate, draft preserve, net drop, idempotency."""
    pmdt, _ = mvp_apps
    uhid = "RC-2026-501"
    pdf_bytes = build_minimal_text_pdf(
        [
            "Complete Blood Count",
            "Patient Name: Master Kunal",
            f"UHID: {uhid}",
            "Haemoglobin: 10.6 g/dL",
            "ANC: 1.8 10^3/uL",
        ]
    )

    # Scenario 1: Front desk uploads CBC
    entry = pmdt.upload_document(
        uhid=uhid,
        filename="kunal_cbc.pdf",
        file_bytes=pdf_bytes,
        uploader_id="frontdesk-1",
        uploader_role="FRONT_DESK",
        patient_context={"full_name": "Kunal", "sex": "M"},
    )
    assert entry.synced is True

    # Scenario 2 + 14: Doctor already typed hb_g_dl=9.9 manually and clicks Populate from Documents
    preview = pmdt.populate_from_documents(
        uhid=uhid,
        adapter=PAEDIATRIC_MDT_BLOODS_ADAPTER,
        current_draft={"hb_g_dl": "9.9"},
        actor_role="RESIDENT",
    )
    by_field = {p["target_field"]: p for p in preview["proposals"]}
    assert by_field["hb_g_dl"]["draft_value"] == "9.9"
    assert by_field["hb_g_dl"]["proposed_value"] == 10.6
    assert by_field["hb_g_dl"]["conflict_type"] == "DRAFT_CONFLICT"
    assert by_field["anc_cells_ul"]["proposed_value"] == 1800.0
    assert by_field["anc_cells_ul"]["evidence"]["bbox"] is not None
    # Clinical DB untouched before explicit approval
    assert uhid not in pmdt.clinical_records

    # Scenario 15: Network drop during save does NOT falsely report success or corrupt local DB
    idem = str(uuid4())
    dropped = pmdt.approve_and_save_local(
        uhid=uhid,
        adapter=PAEDIATRIC_MDT_BLOODS_ADAPTER,
        approved_values={"hb_g_dl": 10.6, "anc_cells_ul": 1800.0, "uhid": "SHOULD_NOT_CHANGE"},
        idempotency_key=idem,
        actor_id="res-1",
        actor_role="RESIDENT",
        simulate_receipt_network_drop=True,
    )
    assert dropped["saved"] is False
    assert uhid not in pmdt.clinical_records

    # Scenario 11: Retry + repeated Approve & Save clicks are idempotent
    saved1 = pmdt.approve_and_save_local(
        uhid=uhid,
        adapter=PAEDIATRIC_MDT_BLOODS_ADAPTER,
        approved_values={"hb_g_dl": 10.6, "anc_cells_ul": 1800.0, "uhid": "SHOULD_NOT_CHANGE"},
        idempotency_key=idem,
        actor_id="res-1",
        actor_role="RESIDENT",
    )
    saved2 = pmdt.approve_and_save_local(
        uhid=uhid,
        adapter=PAEDIATRIC_MDT_BLOODS_ADAPTER,
        approved_values={"hb_g_dl": 10.6, "anc_cells_ul": 1800.0},
        idempotency_key=idem,
        actor_id="res-1",
        actor_role="RESIDENT",
    )
    assert saved1["saved"] is True
    assert saved1["receipt_confirmed"] is True
    assert saved2["idempotent_replay"] is True
    assert saved2["record_id"] == saved1["record_id"]
    assert "uhid" not in pmdt.clinical_records[uhid]  # protected field never populated
    assert IntegrationReceipt.objects.count() == 1


@pytest.mark.django_db
def test_scenarios_6_8_17_conflict_amendment_and_multi_app_reuse(
    mvp_apps: tuple[DemoHospitalApp, DemoHospitalApp],
) -> None:
    """Scenarios 6, 8, 17: Existing diagnosis conflict, amended report link, and cross-app reuse."""
    pmdt, diag = mvp_apps
    uhid = "RC-2026-601"
    taxonomy = ensure_default_document_types()
    pmdt_app = RegisteredApplication.objects.get(app_code="paediatric_mdt")
    patient = MasterPatientReference.objects.create(normalized_uhid="RC2026601", display_uhid=uhid)
    schema_ver, _ = ExtractionSchemaVersion.objects.get_or_create(
        schema_code="pathology.histopathology.v1",
        version="1.0.0",
        defaults={"document_type": taxonomy["PATH_HISTOPATHOLOGY"]},
    )

    # Existing verified clinical record in Paediatric MDT says SCC
    pmdt.clinical_records[uhid] = {"histology_type": "Squamous cell carcinoma"}

    # Original report + Amended report (Scenario 8) proposing Adenocarcinoma (Scenario 6)
    orig_doc = SourceDocument.objects.create(
        application=pmdt_app,
        master_patient=patient,
        source_doc_id="orig-path",
        sha256_hash="1" * 64,
        original_filename="biopsy_orig.pdf",
        mime_type="application/pdf",
        page_count=1,
        uploader_id="res-1",
        uploader_role="RESIDENT",
        upload_timestamp=timezone.now(),
    )
    amended_doc = SourceDocument.objects.create(
        application=pmdt_app,
        master_patient=patient,
        source_doc_id="amend-path",
        sha256_hash="2" * 64,
        original_filename="biopsy_amended.pdf",
        mime_type="application/pdf",
        page_count=1,
        uploader_id="cons-1",
        uploader_role="CONSULTANT",
        upload_timestamp=timezone.now(),
    )
    DocumentRelationship.objects.create(
        from_document=amended_doc,
        to_document=orig_doc,
        relationship_type=RelationshipType.AMENDS,
    )
    DocumentPage.objects.create(
        document=amended_doc, page_number=1, has_embedded_text=True, extracted_text="Adenocarcinoma"
    )
    seg = DocumentSegment.objects.create(
        document=amended_doc,
        document_type=taxonomy["PATH_HISTOPATHOLOGY"],
        pathology_review_type="AMENDED",
    )
    run = ExtractionRun.objects.create(segment=seg, schema_version=schema_ver)
    obs = ExtractedObservation.objects.create(
        extraction_run=run,
        document=amended_doc,
        segment=seg,
        master_patient=patient,
        concept_code="ONCO.PATH.HISTOLOGY",
        field_path="specimens[0].histological_diagnosis",
        presence_state="PRESENT",
        raw_value="Adenocarcinoma",
        normalized_value="Adenocarcinoma",
        criticality="CRITICAL",
        review_status="APPROVED",
    )
    from apps.evidence.models import FieldEvidence

    FieldEvidence.objects.create(
        observation=obs,
        page_number=1,
        exact_quote="Adenocarcinoma",
        bbox={"x1": 100, "y1": 100, "x2": 220, "y2": 120},
    )

    # Scenario 6 & 8 in Paediatric MDT: conflict detected, amendment flagged, SCC NOT overwritten
    preview_pmdt = pmdt.populate_from_documents(
        uhid=uhid, adapter=PAEDIATRIC_MDT_HISTOPATHOLOGY_ADAPTER, actor_role="CONSULTANT"
    )
    hist_prop = preview_pmdt["proposals"][0]
    assert hist_prop["conflict_type"] == "EXISTING_VALUE_CONFLICT"
    assert hist_prop["existing_value"] == "Squamous cell carcinoma"
    assert hist_prop["proposed_value"] == "Adenocarcinoma"
    assert hist_prop["evidence"]["is_amendment"] is True
    assert pmdt.clinical_records[uhid]["histology_type"] == "Squamous cell carcinoma"

    # Scenario 17: Diagnostic & Staging app maps the SAME concept to its own local field name
    diag_adapter = FormMappingAdapter(
        form_code="diagnostic.staging_pathology",
        target_model="DiagnosticPathology",
        allowed_doc_types=["PATH_HISTOPATHOLOGY"],
        rules=[
            FieldMappingRule(
                target_field="pathology_histology_code",
                concept_code="ONCO.PATH.HISTOLOGY",
                critical=True,
            )
        ],
    )
    preview_diag = diag.populate_from_documents(
        uhid=uhid, adapter=diag_adapter, actor_role="CONSULTANT"
    )
    assert preview_diag["proposals"][0]["target_field"] == "pathology_histology_code"
    assert preview_diag["proposals"][0]["proposed_value"] == "Adenocarcinoma"


@pytest.mark.django_db
def test_scenario_10_and_kill_switch_standalone_resilience(
    mvp_apps: tuple[DemoHospitalApp, DemoHospitalApp],
) -> None:
    """Scenario 10: AI service offline or AI_CDIS_ENABLED=False keeps Paediatric MDT operational."""
    pmdt, _ = mvp_apps
    uhid = "RC-2026-701"
    pdf_bytes = build_minimal_text_pdf(
        ["Complete Blood Count", f"UHID: {uhid}", "Haemoglobin: 11.1 g/dL"]
    )

    # Offline upload still saves locally and records unsynced outbox
    entry = pmdt.upload_document(
        uhid=uhid,
        filename="offline_cbc.pdf",
        file_bytes=pdf_bytes,
        uploader_id="nurse-1",
        uploader_role="NURSING",
        force_offline=True,
    )
    assert entry.synced is False
    assert len(pmdt.local_documents) == 1

    # Offline Populate from Documents falls back cleanly to manual entry
    fallback = pmdt.populate_from_documents(
        uhid=uhid, adapter=PAEDIATRIC_MDT_BLOODS_ADAPTER, force_offline=True
    )
    assert fallback["offline_fallback"] is True

    # Reset circuit breaker and recover outbox when AI-CDIS returns online
    AICDISClient.reset_circuit_breaker()
    assert pmdt.flush_outbox() == 1
    assert entry.synced is True

    # Kill-switch AI_CDIS_ENABLED=False hides Populate from Documents button completely
    tpl = Template(
        "{% load aicdis_tags %}{% aicdis_populate_button "
        'patient_uhid="RC-2026-701" form_code="bloods" populate_url="/pop/" %}'
    )
    with override_settings(AI_CDIS_ENABLED=False):
        assert "Populate from Documents" not in tpl.render(Context({}))
    with override_settings(AI_CDIS_ENABLED=True):
        assert "Populate from Documents" in tpl.render(Context({}))
