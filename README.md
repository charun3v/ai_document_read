# AI Document Reading Module — AI Clinical Document Intelligence Service (AI-CDIS)

Centralized, locally hosted clinical document intelligence backend for hospital Django/PostgreSQL applications (starting with the **Paediatric MDT** pilot, expanding to Adult MDT, Diagnostic/Staging, EBRT, Brachytherapy, and Registration).

> **Core Principle:** *Enter data once. Verify it once. Reuse it across authorised hospital applications.*

## Safety Guarantees

1. **Standalone Resilience:** Source hospital applications (Paediatric MDT, EBRT, etc.) remain 100% operational if AI-CDIS is offline or slow.
2. **Human-in-the-Loop Only:** AI-CDIS generates *proposed* structured observations linked to source page coordinates; it never directly writes to clinical tables.
3. **Explicit Null Semantics:** Missing information is recorded as `NOT_REPORTED` (never silently converted to `ABSENT`).
4. **Offline / LAN First:** Zero external cloud AI API calls; all OCR, inference, and storage run inside the hospital LAN.
5. **Source Ownership (Model A):** Each source hospital app owns its original uploaded files; AI-CDIS stores derived OCR/page artifacts and canonical verified extractions.

## Repository Layout

```text
ai_document_read/
├── config/                 # Django settings, URLs, Celery app (Phase 1)
├── apps/                   # Modular Django monolith apps (Phase 1+)
├── ai_engine/              # Preprocessing, OCR, classification, LLM extraction (Phase 1+)
├── schemas/                # Canonical Pydantic v2 & JSON clinical schemas (Phase 0+)
├── integration_sdk/        # Reusable `ai_cdis_client` Django package (Phase 4)
├── mappings/               # App-specific field mapping profiles (e.g., paediatric_mdt)
├── docs/
│   ├── adr/                # Architecture Decision Records
│   └── openapi/            # OpenAPI 3.1 contract drafts
├── tests/
│   ├── fixtures/synthetic/ # Zero-PHI synthetic clinical fixtures
│   ├── unit/               # Schema, validator, and utility tests
│   └── integration/        # API, workflow, and safety scenario tests
├── local_data/             # Gitignored runtime artifacts, logs, and DB volumes
├── pyproject.toml
├── docker-compose.yml
└── .env.example
```

## Documentation Index

- [ARCHITECTURE.md](ARCHITECTURE.md) — System design, component boundaries, and deployment topology
- [REQUIREMENTS.md](REQUIREMENTS.md) — Functional, clinical safety, and non-functional requirements
- [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) — Phased roadmap (Phase 0–8), MVP scope, and checklists
- [DATABASE_DESIGN.md](DATABASE_DESIGN.md) — PostgreSQL ERD, status domains, and indexing strategy
- [API_SPECIFICATION.md](API_SPECIFICATION.md) — REST API v1 contracts, auth headers, and OpenAPI reference
- [CLINICAL_SCHEMAS.md](CLINICAL_SCHEMAS.md) — Canonical observation structure and disease/report schemas
- [INTEGRATION_GUIDE.md](INTEGRATION_GUIDE.md) — Integrating Paediatric MDT and other Django apps
- [SECURITY.md](SECURITY.md) — Access control, prompt injection defense, PHI hygiene, and key rotation
- [TESTING.md](TESTING.md) — Automated tests, 17 safety scenarios, and clinical validation metrics
- [DEPLOYMENT.md](DEPLOYMENT.md) — Local Windows/macOS dev setup and hospital LAN production topology
- [USER_GUIDE.md](USER_GUIDE.md) & [ADMIN_GUIDE.md](ADMIN_GUIDE.md) — Clinical and operational manuals
- [CHANGELOG.md](CHANGELOG.md) | [TODO.md](TODO.md) | [KNOWN_ISSUES.md](KNOWN_ISSUES.md)
