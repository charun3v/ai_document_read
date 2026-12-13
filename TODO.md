# TODO — AI-CDIS

## Phase 0 (Completed & Verified)
- [x] Repository scaffold, `.gitignore`, `pyproject.toml`, `.env.example`, `docker-compose.yml`
- [x] Documentation baseline and ADRs 0001–0005
- [x] OpenAPI v1 draft + canonical Pydantic v2 schemas + synthetic fixtures + Phase 0 unit tests
- [x] Python 3.12 `.venv` created (`3.12.10`), deps installed, `pytest` (7/7), `ruff`, and `mypy` passed
- [ ] Commit and push Phase 0 baseline to `origin/main` (`github.com/charun3v/ai_document_read`)

## Phase 1 (Completed & Verified)
- [x] Set up Python 3.12 `.venv` inside project folder
- [x] Scaffold Django 5.2 project (`config/` and `apps/`)
- [x] Implement core models & initial migrations
- [x] Implement JWT+HMAC app auth, dual-key rotation, RBAC roles, append-only audit log
- [x] Implement document registration, validation, Celery+Valkey tasks, and PDF/OCR extraction
- [ ] Commit and push Phase 0 + Phase 1 to `origin/main`
- [ ] Start PostgreSQL 16 + Valkey 8 (or native Postgres) to verify live `migrate` & worker runtime

## Phase 2 (Completed & Verified)
- [x] Hierarchical document classifier (`LAB_CBC`, `LAB_RENAL_BIOCHEM`, `PATH_HISTOPATHOLOGY`, `IMG_CT_REPORT`, `UNCLASSIFIED`)
- [x] Deterministic table-first CBC / Renal & Biochemistry extractors + Ollama Histopathology & CT extractors
- [x] Deterministic bounding-box evidence matcher + paediatric-aware patient identity verification
- [x] Golden-dataset evaluation harness (`evaluate_extraction`) + live `qwen2.5:3b` smoke benchmark
- [ ] Commit and push Phase 2 to `origin/main`

## Phase 3 (Completed & Verified)
- [x] Offline split-screen verification UI (`/review/segments/{id}/`) & central worklist (`/review/worklist/`)
- [x] Routine section approval, critical-field Consultant gate, draft autosave, review locking & handover
- [x] `POST /api/v1/reviews/`, `GET /api/v1/documents/{id}/evidence/`, signed page image tokens, `GET /api/v1/worklist/`
- [ ] Commit and push Phase 3 to `origin/main`

## Phase 4 — MVP Completion (Completed & Verified)
- [x] Reusable `integration_sdk/` (`ai_cdis_client`) compatible with Django 4.2 & 5.x (fail-open outbox, short timeouts, circuit breaker, `AI_CDIS_ENABLED` kill-switch)
- [x] `POST /api/v1/population-preview/` & `POST /api/v1/integration-receipts/`
- [x] Paediatric MDT field mapping adapter (`mappings/paediatric_mdt/`) & `Populate from Documents` UI widget
- [x] Synthetic Demo Paediatric MDT host (`tests/demo_host/`) + automated acceptance suite (Scenarios 1–8, 10–17 passing)
- [ ] Hook `ai_cdis_client` into live Paediatric MDT repository & push Phase 3–4 to `origin/main`

## Phase 5 — Practical Usability & Multi-Document Segmentation (Completed & Verified)
- [x] Multi-document PDF boundary detection & manual split/merge/reclassify APIs & UI (Scenario 9)
- [x] Bulk upload (`register-bulk/`), mobile camera/clipboard `{% aicdis_upload_widget %}`, & automatic naming
- [x] Smart rescan duplicate & amended report linking + priority queue routing & failed-job recovery
- [x] Commit and push Phase 5 to `origin/main` (`7af0d33`)

## Phase 6 — Expanded Oncology Extraction (Completed & Verified)
- [x] Schemas & extractors for MRI, PET-CT, IHC, Molecular Pathology, Operative Notes, Chemotherapy, EBRT, Brachytherapy, and Discharge Summaries
- [x] Disease-specific oncology pathology extensions (Paediatric tumours, CNS, Breast, H&N, Thoracic, GI, GU, Gyn, Sarcoma, Haematolymphoid)
- [x] Commit and push Phase 6 to `origin/main` (`cc8297e`)

## Phase 7 — Clinical Intelligence (Completed & Verified)
- [x] Longitudinal patient clinical timeline & lab trend views
- [x] Serial imaging lesion tracking (clinician-confirmed matching), clinician-editable summaries, missing-information checklists, and patient-scoped clinical Q&A search
- [x] Screen 3 Patient Clinical Overview UI (`/review/patients/<uhid>/overview/`)
- [x] Commit and push Phase 7 to `origin/main` (`68eeee2`)

## Phase 8 — Advanced Interoperability & Learning (Completed & Verified)
- [x] HL7 FHIR R4 mappers (`DocumentReference`, `DiagnosticReport`, `Observation`, `Condition`, `Procedure`, `Provenance`, `AuditEvent`)
- [x] Structured LIS/HL7 ORU ingestion, deterministic staging separation, & PHI-free extraction correction analytics
- [x] Versioned clinical reference guideline KB (`ClinicalGuidelineDocument`) with activation & rollback isolated from patient records
- [ ] Commit and push Phase 8 to `origin/main`

## Production & Pilot Readiness (Next)
- [ ] Start PostgreSQL 16 + Valkey 8 (`docker compose up -d postgres valkey`) and run live `migrate` + Celery workers
- [ ] Curate de-identified clinical evaluation corpus and benchmark Qwen vs MedGemma on production GPU hardware
- [ ] Integrate `ai-cdis-client` into the live **Paediatric MDT** repository
