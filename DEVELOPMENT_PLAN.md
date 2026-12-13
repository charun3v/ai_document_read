# Development Plan & Phase Roadmap

## Phase Overview

| Phase | Scope | Status |
| :--- | :--- | :--- |
| **Phase 0** | Architecture, repo, pinned deps, docs/ADRs, OpenAPI draft, canonical Pydantic schemas, synthetic fixtures | **Completed & Verified** |
| **Phase 1** | Core Django service, PostgreSQL models, app registry/auth, document registration, Celery+Valkey, preprocessing & basic OCR | **Completed & Verified (SQLite eager test suite; Postgres/Valkey runtime pending Docker)** |
| **Phase 2** | Classifier, CBC/RFT/Histopathology/CT schemas, deterministic lab table parser, Pydantic validation, bbox evidence alignment, patient ID check, SHA-256 dedup, eval harness | **Completed & Verified** |
| **Phase 3** | Split-screen review UI, critical-field gates, section approval, draft autosave, review locks, worklist, evidence APIs | **Completed & Verified** |
| **Phase 4 (MVP)** | `ai_cdis_client` integration SDK, **Paediatric MDT** mappings, **Populate from Documents**, conflict/draft preservation, idempotent atomic save, receipts, MVP acceptance tests | **Completed & Verified (Scenarios 1–8, 10–17; Scenario 9 multi-doc split in Phase 5)** |
| **Phase 5** | Bulk/camera/scanner upload, multi-doc PDF segmentation + split/merge UI, near-duplicate & amended report linking, `Approve & Open Next`, queue prioritization | Pending |
| **Phase 6** | MRI, PET-CT, IHC, Molecular pathology, Operative notes, Chemo/EBRT/Brachytherapy records, Discharge summaries, disease-site schemas | Pending |
| **Phase 7** | Longitudinal timelines, lab trends, serial imaging comparison, clinician-editable summaries, missing-info checklists, patient doc search | Pending |
| **Phase 8** | LIS/RIS ingestion, FHIR interfaces, correction analytics, optional guideline pgvector KB, controlled model evaluation | Pending |

## Phase 0 Checklist

- [x] Inspect local development environment and hardware constraints
- [x] Initialize Git repository and strict PHI-safe `.gitignore`
- [x] Create pinned `pyproject.toml`, `.env.example`, and local `docker-compose.yml`
- [x] Author core documentation baseline and ADRs `0001`–`0005`
- [x] Define OpenAPI v1 specification and canonical Pydantic v2 schemas
- [x] Add synthetic zero-PHI fixtures and pass Phase 0 automated schema tests (`pytest` 7/7, `ruff`, `mypy`)

## Phase 1 Checklist (Completed)

- [x] Scaffold Django 5.2 LTS project (`config/` + modular `apps/`)
- [x] Implement PostgreSQL-ready models & migrations (`RegisteredApplication`, `MasterPatientReference`, `SourceDocument`, `DocumentPage`, `ProcessingJob`, `ProcessingAttempt`, `AuditLog`)
- [x] Implement Service JWT + HMAC auth, dual-secret rotation, correlation IDs, PHI-redacted logging
- [x] Implement `POST /api/v1/documents/register/`, magic-byte & encrypted-PDF checks, protected artifact storage
- [x] Configure Celery + Valkey (`ocr_queue`), status/process/health endpoints
- [x] Implement PDF embedded-text extraction (`pdfplumber`/`pypdfium2`) + OCR fallback (`fallback.py`, Tesseract-ready)
- [x] Verify with Phase 1 unit, security, and integration tests (`pytest` 19/19, `ruff`, `mypy`)
