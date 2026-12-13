"""Unit tests for Phase 6 oncology classification and Pydantic schemas."""

from __future__ import annotations

from ai_engine.classifiers.document_classifier import classify_document_text
from schemas.brachytherapy.brachy_record import BrachytherapyRecordSchemaV1
from schemas.canonical import PresenceState
from schemas.chemotherapy.chemo_record import ChemotherapyRecordSchemaV1
from schemas.discharge.discharge_summary import DischargeSummarySchemaV1
from schemas.ihc.ihc_panel import IHCSchemaV1, IHCStatus
from schemas.imaging.mri_pet_report import MRIReportSchemaV1, PETCTReportSchemaV1
from schemas.molecular.molecular_panel import AlterationType, MolecularPathologySchemaV1
from schemas.pathology.disease_sites import DiseaseSiteHistopathologyV2, DiseaseSiteProfile
from schemas.radiotherapy.ebrt_summary import RadiotherapySummarySchemaV1
from schemas.surgery.operative_note import OperativeNoteSchemaV1


def test_classifier_distinguishes_all_phase6_oncology_types() -> None:
    samples = [
        (
            "IMG_MRI_REPORT",
            "MRI Brain With Gadolinium\nT2W FLAIR hyperintensity\nImpression: Glioma",
        ),
        (
            "IMG_PET_CT_REPORT",
            "18F-FDG PET-CT Whole Body\nSUVmax 14.2 hypermetabolic\nImpression: Active",
        ),
        ("PATH_IHC", "Immunohistochemistry Report\nAntibody clone SP1\nKi-67 40% Positive"),
        (
            "PATH_MOLECULAR",
            "Molecular Pathology NGS Panel\nIDH1 mutation detected; 1p/19q intact; MSI stable",
        ),
        (
            "TRT_OPERATIVE_NOTE",
            "Operative Note\nProcedure performed: Nephrectomy\nResidual disease: None",
        ),
        (
            "TRT_CHEMOTHERAPY",
            "Chemotherapy Cycle 2\nRegimen: Vincristine Actinomycin-D\nIV infusion",
        ),
        (
            "TRT_RADIOTHERAPY",
            "Radiotherapy Summary\nIMRT 50.4 Gy in 28 fractions\nDelivered dose: 50.4 Gy",
        ),
        (
            "TRT_BRACHYTHERAPY",
            "Brachytherapy Record\nHDR Ir-192 Tandem and Ovoids applicator\nHR-CTV D90",
        ),
        (
            "CLIN_DISCHARGE_SUMMARY",
            "Discharge Summary\nAdmission date: 01-11-2026\n"
            "Hospital course\nFollow-up instructions",
        ),
    ]
    for expected, text in samples:
        assert classify_document_text(text).doc_type_code == expected


def test_phase6_schemas_validate_critical_oncology_distinctions() -> None:
    rt = RadiotherapySummarySchemaV1.model_validate(
        {
            "courses": [
                {
                    "treatment_site": "Posterior fossa",
                    "technique": "VMAT",
                    "planned_dose_gy": 54.0,
                    "delivered_dose_gy": 50.4,
                    "planned_fractions": 30,
                    "delivered_fractions": 28,
                    "reirradiation_status": "ABSENT",
                }
            ]
        }
    )
    assert rt.courses[0].planned_dose_gy != rt.courses[0].delivered_dose_gy

    pet = PETCTReportSchemaV1.model_validate(
        {
            "lesions": [
                {
                    "anatomical_location": "Mediastinal node",
                    "certainty": "SUSPECTED",
                    "suv_max": 4.2,
                }
            ]
        }
    )
    assert pet.lesions[0].suv_max == 4.2

    ihc = IHCSchemaV1.model_validate(
        {"markers": [{"marker_name": "Desmin", "status": "POSITIVE", "percentage": 80.0}]}
    )
    assert ihc.markers[0].status == IHCStatus.POSITIVE

    mol = MolecularPathologySchemaV1.model_validate(
        {
            "alterations": [
                {"gene": "MYCN", "alteration_type": "AMPLIFICATION", "presence_state": "PRESENT"}
            ],
            "msi_status": "MSS",
        }
    )
    assert mol.alterations[0].alteration_type == AlterationType.AMPLIFICATION

    site_path = DiseaseSiteHistopathologyV2.model_validate(
        {
            "disease_site_profile": "CNS",
            "site_biomarkers": {"idh_status": "Wildtype", "mgmt_methylation": "NOT_REPORTED"},
        }
    )
    assert site_path.disease_site_profile == DiseaseSiteProfile.CNS
    assert site_path.site_biomarkers.mgmt_methylation == PresenceState.NOT_REPORTED

    assert MRIReportSchemaV1().modality == "MRI"
    assert OperativeNoteSchemaV1(procedure_performed="Resection").procedure_performed == "Resection"
    assert ChemotherapyRecordSchemaV1(regimen="VAC").regimen == "VAC"
    assert BrachytherapyRecordSchemaV1(total_dose_gy=28.0).total_dose_gy == 28.0
    assert DischargeSummarySchemaV1(primary_diagnosis="Wilms").primary_diagnosis == "Wilms"
