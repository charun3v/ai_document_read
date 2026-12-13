# Changelog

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
