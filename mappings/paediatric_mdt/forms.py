"""Paediatric MDT declarative mappings from canonical AI-CDIS concepts to host fields."""

from __future__ import annotations

from ai_cdis_client.adapters import FieldMappingRule, FormMappingAdapter

PAEDIATRIC_MDT_BLOODS_ADAPTER = FormMappingAdapter(
    form_code="paediatric_mdt.baseline_bloods",
    target_model="PaediatricMDTLabPanel",
    allowed_doc_types=["LAB_CBC", "LAB_RENAL_BIOCHEM"],
    protected_fields={"uhid", "patient_id"},
    rules=[
        FieldMappingRule(target_field="hb_g_dl", concept_code="LOINC:718-7"),
        FieldMappingRule(target_field="wbc_10_3_ul", concept_code="LOINC:6690-2"),
        FieldMappingRule(target_field="anc_cells_ul", concept_code="LOINC:751-8"),
        FieldMappingRule(target_field="platelets_10_3_ul", concept_code="LOINC:777-3"),
        FieldMappingRule(target_field="creatinine_mg_dl", concept_code="LOINC:2160-0"),
    ],
)

PAEDIATRIC_MDT_HISTOPATHOLOGY_ADAPTER = FormMappingAdapter(
    form_code="paediatric_mdt.histopathology",
    target_model="PaediatricMDTPathologyRecord",
    allowed_doc_types=["PATH_HISTOPATHOLOGY"],
    protected_fields={"uhid", "approved_by_consultant"},
    rules=[
        FieldMappingRule(
            target_field="tumour_site", concept_code="ONCO.PATH.PRIMARY_SITE", critical=True
        ),
        FieldMappingRule(
            target_field="laterality", concept_code="ONCO.PATH.LATERALITY", critical=True
        ),
        FieldMappingRule(
            target_field="histology_type", concept_code="ONCO.PATH.HISTOLOGY", critical=True
        ),
        FieldMappingRule(
            target_field="histological_grade", concept_code="ONCO.PATH.GRADE", critical=False
        ),
        FieldMappingRule(
            target_field="margin_status", concept_code="ONCO.PATH.MARGINS", critical=True
        ),
        FieldMappingRule(
            target_field="lvi_status", concept_code="ONCO.PATH.LVI", critical=True
        ),
        FieldMappingRule(
            target_field="pni_status", concept_code="ONCO.PATH.PNI", critical=True
        ),
        FieldMappingRule(
            target_field="final_diagnosis",
            concept_code="ONCO.PATH.FINAL_DIAGNOSIS",
            critical=True,
        ),
    ],
)

PAEDIATRIC_MDT_CT_ADAPTER = FormMappingAdapter(
    form_code="paediatric_mdt.ct_staging",
    target_model="PaediatricMDTImagingRecord",
    allowed_doc_types=["IMG_CT_REPORT", "IMG_MRI_REPORT", "IMG_PET_CT_REPORT"],
    protected_fields={"uhid"},
    rules=[
        FieldMappingRule(
            target_field="imaging_impression", concept_code="ONCO.IMG.IMPRESSION", critical=False
        ),
        FieldMappingRule(
            target_field="imaging_lesions", concept_code="ONCO.IMG.LESION", critical=True
        ),
    ],
)

PAEDIATRIC_MDT_RADIOTHERAPY_ADAPTER = FormMappingAdapter(
    form_code="paediatric_mdt.radiotherapy_history",
    target_model="PaediatricMDTRadiotherapyCourse",
    allowed_doc_types=["TRT_RADIOTHERAPY", "TRT_BRACHYTHERAPY"],
    protected_fields={"uhid"},
    rules=[
        FieldMappingRule(target_field="rt_site", concept_code="ONCO.RT.SITE", critical=True),
        FieldMappingRule(
            target_field="planned_dose_gy", concept_code="ONCO.RT.PLANNED_DOSE_GY", critical=True
        ),
        FieldMappingRule(
            target_field="delivered_dose_gy",
            concept_code="ONCO.RT.DELIVERED_DOSE_GY",
            critical=True,
        ),
    ],
)
