# Changelog

## [0.9.0-phase8] - 2026-12-13
### Added
- Created `apps/terminology` (`TerminologyMapping`, HL7 FHIR R4 Bundle mapper `build_fhir_r4_bundle`, HL7 v2 ORU LIS ingestion `ingest_hl7_oru_message`, and deterministic staging separation bridge `compute_staging_proposal`)
- Created `apps/administration` (`ClinicalGuidelineDocument` versioned guideline KB with activation/rollback isolated from patient records, plus PHI-free `compute_correction_analytics` and `/review/admin/analytics/` dashboard)
- Added `/api/v1/patients/{uhid}/fhir-bundle/`, `/api/v1/patients/{uhid}/staging-proposal/`, `/api/v1/ingest/lis-oru/`, `/api/v1/admin/correction-analytics/`, `/api/v1/admin/guidelines/`, and `/rollback/`
- Verified `54/54` pytest tests passing (`ruff` and `mypy` clean across 189 files)

## [0.8.0-phase7] - 2026-12-13
### Added
- Created `apps/clinical_intelligence` (`LesionTrackingLink`, `CompletenessChecklistConfig`, `ClinicalSummaryDraft`) with initial Django migrations
- Implemented longitudinal verified timeline (`build_patient_timeline`) strictly separating `event_date`, `report_date`, `upload_date`, and `verification_date`
- Implemented date-wise lab trend tracking (`build_lab_trends`), clinician-confirmed serial lesion matching (`confirm_lesion_match`), and configurable missing-information checklists (`BREAST`, `HEAD_AND_NECK`, `CNS`, `PAEDIATRIC`)
- Implemented traceable clinician-editable clinical summaries (`MDT`, `PREVIOUS_RT`, `REIRRADIATION`, etc.) and strictly UHID-isolated patient document search
- Added Screen 3 Patient Clinical Overview UI (`/review/patients/<uhid>/overview/`) and REST APIs (`/timeline/`, `/lab-trends/`, `/serial-imaging/`, `/completeness/`, `/summaries/`, `/search/`)
- Verified `52/52` pytest tests passing (`ruff` and `mypy` clean across 171 files)

## [0.7.0-phase6] - 2026-12-13
### Added
- Added Pydantic v2 clinical schemas for MRI (`imaging.mri_report.v1`), PET-CT (`imaging.pet_ct_report.v1`), IHC (`pathology.ihc.v1`), Molecular Pathology (`pathology.molecular.v1`), Disease-Site Histopathology (`pathology.histopathology.v2`), Operative Notes (`treatment.operative_note.v1`), Chemotherapy (`treatment.chemotherapy.v1`), EBRT (`treatment.radiotherapy.v1`), Brachytherapy (`treatment.brachytherapy.v1`), and Discharge Summaries (`clinical.discharge_summary.v1`)
- Expanded `apps/classification/taxonomy.py`, `document_classifier.py`, and `page_segmenter.py` across all new oncology document types
- Refactored `ai_engine/extractors/clinical_llm_extractor.py` and `apps/extraction/services.py` into parameterized registry-driven extractors and persistence handlers
- Added `PAEDIATRIC_MDT_RADIOTHERAPY_ADAPTER` in `mappings/paediatric_mdt/forms.py`
- Verified `50/50` pytest tests passing (`ruff` and `mypy` clean across 162 files)

## [0.6.0-phase5] - 2026-12-13
### Added
- Implemented multi-document PDF boundary detection (`ai_engine/segmentation/page_segmenter.py`) and page-scoped per-segment extraction (`extract_segment`)
- Implemented manual segment split, merge, and reclassification APIs (`/segments/split/`, `/segments/merge/`, `/segments/<id>/`) and browser UI (`/review/documents/<id>/segments/`)
- Added smart rescan duplicate detection (`RESCANNED_DUPLICATE`), automatic amended/addendum linking (`AMENDS`/`ADDENDUM_TO`), and `auto_display_title` generation (`ai_engine/validation/duplicate_detector.py`)
- Added `POST /api/v1/documents/register-bulk/`, priority Celery queue routing (`urgent_queue`, `ocr_queue`, `bulk_queue`), `POST /api/v1/processing/retry-failed/`, and reusable `{% aicdis_upload_widget %}` (drag-drop, multi-file, camera capture, clipboard paste)
- Verified all 17 Essential Acceptance Scenarios (`39/39` pytest tests passing; `ruff` and `mypy` clean across 144 files)

## [0.5.0-phase4-mvp] - 2026-12-13
### Added
- Created `apps/integrations` (`IntegrationReceipt` append-only model, `POST /api/v1/population-preview/`, `POST /api/v1/integration-receipts/`) with draft/existing discrepancy detection and amended-report provenance flags
- Built standalone `integration_sdk/` (`ai-cdis-client` v0.1.0, compatible with Django 4.2 & 5.x) featuring JWT+HMAC signing, 3s short timeouts, circuit breaker, fail-open local outbox (`outbox.py`), `FormMappingAdapter`, and `{% aicdis_populate_button %}` controlled by `AI_CDIS_ENABLED`
- Created Paediatric MDT mapping profiles (`mappings/paediatric_mdt/forms.py`) for baseline bloods, histopathology, and CT staging
- Created synthetic Demo Paediatric MDT host (`tests/demo_host/paediatric_mdt_sim.py`) and Phase 4 MVP acceptance suite (`35/35` pytest tests passing; `ruff` and `mypy` clean across 138 files)
- Fixed caret (`^`) tokenization in `ai_engine/evidence/bbox_aligner.py` so units like `10^3/uL` match exact bounding boxes

## [0.4.0-phase3] - 2026-12-13
### Added
- Created `apps/review` (`ReviewSession` locking + draft autosave, append-only `FieldReviewEvent`, append-only `IdentityOverrideEvent`) with initial migrations
- Implemented RBAC verification rules (`FRONT_DESK`/`NURSING`/`ADMIN` blocked from clinical approval; `RESIDENT` allowed routine approval & escalation; `CONSULTANT` required for `CRITICAL` fields & identity overrides)
- Implemented `POST /api/v1/reviews/lock/`, `PATCH /api/v1/reviews/{id}/draft/`, `POST /api/v1/reviews/` (with `Idempotency-Key`), `POST /api/v1/documents/{id}/identity-override/`, and `GET /api/v1/worklist/`
- Implemented `GET /api/v1/documents/{id}/evidence/` and short-lived signed page image endpoint `/api/v1/documents/{id}/evidence/page/{page}/`
- Added offline server-rendered central worklist (`/review/worklist/`) and split-screen verification UI (`/review/segments/{id}/`) with zoom/rotate/pagination, `0..1000` bbox highlighting, section approval, and `Approve & Open Next`
- Verified `32/32` tests passing (`ruff` and `mypy` clean across 118 files)

## [0.3.0-phase2] - 2026-12-13
### Added
- Created `apps/classification`, `apps/extraction`, and `apps/evidence` with initial Django migrations
- Implemented rule-based hierarchical classifier (`LAB_CBC`, `LAB_RENAL_BIOCHEM`, `PATH_HISTOPATHOLOGY`, `IMG_CT_REPORT`, `UNCLASSIFIED`)
- Implemented deterministic table-first & unit-converting lab parser (`ai_engine/extractors/lab_table_parser.py`) with Hb plausibility checks
- Implemented prompt-injection-hardened `OllamaClient` (`ai_engine/llm/client.py`) and Pydantic-validated Histopathology & CT extractors
- Implemented deterministic `0..1000` bounding-box evidence aligner (`ai_engine/evidence/bbox_aligner.py`) and paediatric-aware patient identity verifier (`ai_engine/validation/patient_identity.py`)
- Added `/api/v1/documents/{id}/segments/`, `/extractions/`, and `/api/v1/patients/{uhid}/available-extractions/`
- Added `python manage.py evaluate_extraction` golden benchmark CLI (`evaluation/v1/golden_cases.json`)
- Pulled `qwen2.5:3b` into `D:\n3v\My projects\AI models` and verified live extraction (`28/28` pytest passing; `ruff` and `mypy` clean)

## [0.2.0-phase1] - 2026-12-13
### Added
- Scaffolded Django 5.2.20 modular monolith (`config/` + `apps/accounts`, `application_registry`, `patients`, `audit`, `documents`, `processing`) and Celery config
- Implemented `RegisteredApplication` with encrypted dual-secret rotation and `ServiceJWTAndHMACAuthentication`
- Implemented append-only `AuditLog`, `CorrelationIdMiddleware`, uniform error envelope, and PHI-redacting `structlog` processor
- Implemented `SourceDocument`, `DocumentPage`, `DocumentRelationship`, `MasterPatientReference`, `PatientAppCrosswalk`, `ProcessingJob`, `ProcessingAttempt`, and initial Django migrations
- Implemented magic-byte/encrypted-PDF validation, `pdfplumber` + `pypdfium2` embedded text + `0..1000` bbox extraction, and Tesseract-ready OCR fallback
- Implemented `/api/v1/health/`, `/api/v1/documents/register/`, `/process/`, `/status/`, `/audit/`, and `/api/schema/`
- Added Phase 1 unit, security, and integration tests (19/19 passing; `ruff` and `mypy` clean)

## [0.1.0-phase0] - 2026-12-12
### Added
- Initialized Git repository and PHI-safe `.gitignore`
- Created `pyproject.toml` (Python 3.11–3.13, Django 5.2 LTS, DRF, Pydantic v2, permissive PDF/Valkey stack)
- Created `.env.example` and local `docker-compose.yml` using `./local_data/`
- Authored full documentation baseline (`ARCHITECTURE.md`, `REQUIREMENTS.md`, `DEVELOPMENT_PLAN.md`, `DATABASE_DESIGN.md`, `API_SPECIFICATION.md`, `CLINICAL_SCHEMAS.md`, `INTEGRATION_GUIDE.md`, `SECURITY.md`, `TESTING.md`, `DEPLOYMENT.md`)
- Authored ADRs `0001`–`0005`
- Drafted OpenAPI 3.1 v1 specification (`docs/openapi/v1.yaml`)
- Implemented canonical Pydantic v2 schemas (`schemas/canonical.py` and MVP report schemas) with synthetic zero-PHI fixtures and Phase 0 unit tests
