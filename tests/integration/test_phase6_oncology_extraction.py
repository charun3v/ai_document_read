"""Integration tests for Phase 6 oncology extraction and Paediatric MDT RT population."""

from __future__ import annotations

from typing import Any

import pytest
from apps.application_registry.models import RegisteredApplication
from apps.documents.models import DocumentPage, SourceDocument
from apps.extraction.services import run_phase2_extraction
from apps.integrations.services import generate_population_preview
from apps.patients.models import MasterPatientReference
from django.utils import timezone
from mappings.paediatric_mdt.forms import PAEDIATRIC_MDT_RADIOTHERAPY_ADAPTER
from rest_framework.test import APIClient


class _PayloadMapLLM:
    def __init__(self, payloads: dict[str, dict[str, Any]]) -> None:
        self.payloads = payloads

    def extract_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        document_text: str,
        json_schema: dict[str, Any],
    ) -> dict[str, Any]:
        for key, payload in self.payloads.items():
            if key in document_text:
                return payload
        raise ValueError("Unexpected test document text")


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("marker", "doc_text", "llm_payload", "expected_concept"),
    [
        (
            "MRI Brain",
            "MRI Brain With Gadolinium\nUHID: RC2026610\nT2W FLAIR\n"
            "Findings: Posterior fossa mass\nImpression: Medulloblastoma",
            {
                "anatomical_region": "Brain",
                "lesions": [{"anatomical_location": "Posterior fossa", "certainty": "CONFIRMED"}],
                "impression": "Medulloblastoma",
            },
            "ONCO.IMG.IMPRESSION",
        ),
        (
            "PET-CT",
            "18F-FDG PET-CT Whole Body\nUHID: RC2026610\nSUVmax 9.1 hypermetabolic\n"
            "Findings: Retroperitoneal node\nImpression: Active nodal disease",
            {
                "lesions": [
                    {
                        "anatomical_location": "Retroperitoneal node",
                        "certainty": "CONFIRMED",
                        "suv_max": 9.1,
                    }
                ],
                "impression": "Active nodal disease",
            },
            "ONCO.IMG.LESION",
        ),
        (
            "Immunohistochemistry",
            "Immunohistochemistry Report\nUHID: RC2026610\nAntibody clone D33\nDesmin: Positive",
            {
                "markers": [
                    {
                        "marker_name": "Desmin",
                        "status": "POSITIVE",
                        "result_as_reported": "Positive",
                    }
                ]
            },
            "ONCO.IHC.DESMIN",
        ),
        (
            "Molecular Pathology",
            "Molecular Pathology NGS Panel\nUHID: RC2026610\nMYCN amplification present\nMSI: MSS",
            {
                "alterations": [
                    {
                        "gene": "MYCN",
                        "alteration_type": "AMPLIFICATION",
                        "presence_state": "PRESENT",
                    }
                ],
                "msi_status": "MSS",
            },
            "ONCO.MOL.MYCN",
        ),
        (
            "Operative Note",
            "Operative Note\nUHID: RC2026610\nProcedure performed: Left nephrectomy\n"
            "Residual disease: Gross total resection",
            {
                "procedure_performed": "Left nephrectomy",
                "anatomical_site": "Left kidney",
                "extent_of_resection": "Gross total resection",
                "residual_disease": "None",
            },
            "ONCO.SURG.PROCEDURE",
        ),
        (
            "Chemotherapy",
            "Chemotherapy Administration Record\nUHID: RC2026610\nRegimen: VAC\n"
            "Cycle 1\nIV infusion Vincristine 1.5 mg",
            {
                "regimen": "VAC",
                "cycle_number": 1,
                "drugs": [
                    {
                        "drug_name": "Vincristine",
                        "planned_dose": 1.5,
                        "delivered_dose": 1.5,
                        "dose_unit": "mg",
                    }
                ],
            },
            "ONCO.CHEMO.REGIMEN",
        ),
        (
            "Brachytherapy",
            "Brachytherapy Treatment Record\nUHID: RC2026610\n"
            "HDR Ir-192 Tandem and Ovoids applicator\nHR-CTV D90 28 Gy",
            {
                "treatment_site": "Pelvis",
                "applicator": "Tandem and Ovoids",
                "dose_per_fraction_gy": 7.0,
                "total_dose_gy": 28.0,
                "number_of_fractions": 4,
            },
            "ONCO.BRACHY.TOTAL_DOSE_GY",
        ),
        (
            "Discharge Summary",
            "Discharge Summary\nUHID: RC2026610\nAdmission date: 2026-11-01\n"
            "Hospital course uneventful\nFollow-up instructions: OPD 2 weeks",
            {
                "primary_diagnosis": "Acute lymphoblastic leukaemia",
                "treatment_administered": "Induction phase completed",
                "follow_up_instructions": "OPD 2 weeks",
            },
            "ONCO.CLIN.PRIMARY_DIAGNOSIS",
        ),
    ],
)
def test_phase6_expanded_oncology_extraction_pipeline(
    marker: str,
    doc_text: str,
    llm_payload: dict[str, Any],
    expected_concept: str,
) -> None:
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    patient = MasterPatientReference.objects.create(
        normalized_uhid="RC2026610", display_uhid="RC-2026-610"
    )
    doc = SourceDocument.objects.create(
        application=app,
        master_patient=patient,
        source_doc_id=f"p6-{marker}",
        sha256_hash=marker.encode().hex().ljust(64, "0")[:64],
        original_filename="report.pdf",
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
        extracted_text=doc_text,
        word_boxes=[{"text": marker.split()[0], "bbox": [100, 100, 200, 120]}],
    )
    run = run_phase2_extraction(doc, llm_client=_PayloadMapLLM({marker: llm_payload}))
    assert run is not None
    assert run.status == "COMPLETED"
    assert run.observations.filter(concept_code=expected_concept).exists()


@pytest.mark.django_db
def test_radiotherapy_summary_extraction_and_paediatric_mdt_population() -> None:
    app = RegisteredApplication.objects.create(app_code="paediatric_mdt", name="Paediatric MDT")
    patient = MasterPatientReference.objects.create(
        normalized_uhid="RC2026620", display_uhid="RC-2026-620"
    )
    doc = SourceDocument.objects.create(
        application=app,
        master_patient=patient,
        source_doc_id="rt-620",
        sha256_hash="f" * 64,
        original_filename="ebrt_summary.pdf",
        mime_type="application/pdf",
        page_count=1,
        uploader_id="res-1",
        uploader_role="RESIDENT",
        upload_timestamp=timezone.now(),
    )
    rt_text = (
        "Radiotherapy Summary\nUHID: RC-2026-620\n"
        "Site: Craniospinal axis\nVMAT\n"
        "Planned dose: 36.0 Gy in 20 fractions\nDelivered dose: 36.0 Gy"
    )
    DocumentPage.objects.create(
        document=doc,
        page_number=1,
        has_embedded_text=True,
        extracted_text=rt_text,
        word_boxes=[{"text": "36.0", "bbox": [100, 200, 150, 220]}],
    )
    llm = _PayloadMapLLM(
        {
            "Radiotherapy Summary": {
                "courses": [
                    {
                        "treatment_site": "Craniospinal axis",
                        "technique": "VMAT",
                        "planned_dose_gy": 36.0,
                        "delivered_dose_gy": 36.0,
                        "planned_fractions": 20,
                        "delivered_fractions": 20,
                    }
                ]
            }
        }
    )
    run = run_phase2_extraction(doc, llm_client=llm)
    assert run is not None
    assert run.status == "COMPLETED"

    preview = generate_population_preview(
        application=app,
        master_patient_id="RC-2026-620",
        target_form=PAEDIATRIC_MDT_RADIOTHERAPY_ADAPTER.form_code,
        field_mappings=PAEDIATRIC_MDT_RADIOTHERAPY_ADAPTER.to_payload(),
        allowed_doc_types=PAEDIATRIC_MDT_RADIOTHERAPY_ADAPTER.allowed_doc_types,
    )
    by_field = {p["target_field"]: p for p in preview["proposals"]}
    assert by_field["rt_site"]["proposed_value"] == "Craniospinal axis"
    assert by_field["planned_dose_gy"]["proposed_value"] == 36.0
    assert by_field["delivered_dose_gy"]["proposed_value"] == 36.0
    assert by_field["delivered_dose_gy"]["requires_individual_confirmation"] is True
    assert APIClient is not None
