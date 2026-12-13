# Clinical Schemas — AI-CDIS

## 1. Canonical Observation Contract

Every extracted data point maps to `CanonicalObservation` (`schemas/canonical.py`):
- **Identity & Provenance:** `observation_id`, `document_id`, `segment_id`, `schema_code`, `schema_version`, `model_identifier`, `extraction_method`.
- **Concept & Value:** `concept_code`, `terminology_system`, `field_path`, `entity_group` (e.g., specimen/lesion index), `presence_state`, `raw_value`, `normalized_value`, `raw_unit`, `normalized_unit`, `data_type`.
- **Paediatric & Clinical Context:** `observation_date`, `patient_age_at_test_days`, `reported_reference_range_low`, `reported_reference_range_high`, `reported_abnormality_flag`, `criticality`.
- **Validation & Review:** `validation_status`, `validation_flags`, `review_status`, `evidence[]`.

## 2. Explicit `PresenceState` Enum

- `PRESENT` — Explicitly documented as present/positive/measured.
- `ABSENT` — Explicitly documented as absent/negative (e.g., *"Perineural invasion: Not identified"*).
- `NOT_REPORTED` — Not mentioned in the report (never converted to `ABSENT`).
- `NOT_ASSESSED` — Explicitly stated as not evaluated / insufficient specimen.
- `NOT_APPLICABLE`, `UNKNOWN`, `EQUIVOCAL`, `INDETERMINATE`, `UNABLE_TO_EXTRACT`.

## 3. MVP Schemas (Phase 0 / Phase 2)

1. **`lab.cbc.v1`** (`schemas/laboratory/cbc.py`): Haemoglobin, Total WBC, ANC, ALC, Platelets, RBC, Haematocrit, MCV, MCH, MCHC, Differentials + specimen/collection/report dates + paediatric reference ranges.
2. **`lab.renal_biochem.v1`** (`schemas/laboratory/renal_biochem.py`): Creatinine, Urea, BUN, eGFR (strictly distinguished `reported` vs `calculated`), Sodium, Potassium, Calcium, Magnesium, Phosphate, Chloride, Bilirubin, AST, ALT, ALP, Albumin, Total Protein.
3. **`pathology.histopathology.v1`** (`schemas/pathology/histopathology.py`): Specimen(s), procedure, site/subsite/laterality, histology, subtype, grade, tumour size, DOI, LVI, PNI, margins, nodes examined/positive, ENE, reported pTNM, final diagnosis, amendment/slide-review metadata.
4. **`imaging.ct_report.v1`** (`schemas/imaging/ct_report.py`): Anatomical region, contrast, comparison study, lesions[] (location, axes/dimensions, units, certainty: `CONFIRMED | SUSPECTED | NEGATED | HISTORICAL`), nodal status, metastatic findings, impression.
