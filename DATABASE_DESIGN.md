# Database Design — AI-CDIS (PostgreSQL 16+)

## 1. Design Principles

- **Own Database:** AI-CDIS uses an isolated PostgreSQL database (`aicdis_db`), never querying hospital application databases directly.
- **UUID Primary Keys:** Globally unique identifiers for documents, segments, observations, and review sessions; `BIGSERIAL` for high-volume append-only `AuditLog`.
- **Hybrid Relational + JSONB:** Core queryable clinical attributes (`master_patient_id`, `concept_code`, `presence_state`, `event_date`, `review_status`, `criticality`) are typed relational columns with B-tree/composite indexes; nested lesion/specimen details live in schema-validated `JSONB` with GIN indexes.
- **Separated Status Domains:**
  - `SourceDocument.ingest_status`: `UPLOADED | REGISTERED | UNAVAILABLE | INVALID | REJECTED`
  - `ProcessingJob.status`: `PENDING | QUEUED | PREPROCESSING | OCR | CLASSIFYING | EXTRACTING | VALIDATING | COMPLETED | FAILED | CANCELLED`
  - `ExtractedObservation.review_status`: `PENDING | DRAFT | PARTIALLY_REVIEWED | ESCALATED | APPROVED | REJECTED | SUPERSEDED`
  - `IntegrationReceipt.delivery_status`: `NOT_REQUESTED | PROPOSAL_GENERATED | DRAFT_POPULATED | AWAITING_APPROVAL | SAVED | CONFLICT | DELIVERY_FAILED`

## 2. Core Entities

- **Application & Identity:** `RegisteredApplication` (with dual active secrets for zero-downtime rotation), `MasterPatientReference` (unique normalized `uhid`), `PatientAppCrosswalk`, `PatientIdentityCheck`.
- **Documents & Preprocessing:** `SourceDocument` (`sha256_hash`, `normalized_text_hash`, `storage_mode`, `is_external_institution`), `DocumentRelationship` (`EXACT_DUPLICATE`, `RESCANNED_DUPLICATE`, `AMENDS`, `ADDENDUM_TO`), `DocumentPage`, `DocumentSegment` (`start_page`, `end_page`, `pathology_review_type`), `DocumentType`.
- **Processing & Schemas:** `ProcessingJob`, `ProcessingAttempt`, `ExtractionSchema`, `ExtractionSchemaVersion` (`DRAFT | TESTING | APPROVED | ACTIVE | DEPRECATED | ARCHIVED`), `ModelRegistry`, `ExtractionRun`.
- **Clinical Output & Traceability:** `ExtractedObservation`, `FieldEvidence` (`page_number`, `exact_quote`, `bbox`, `table_row`, `table_col`, `evidence_quality`).
- **Verification & Audit (Append-Only):** `ReviewSession` (soft lock + expiry), `FieldReviewEvent`, `IntegrationReceipt` (`idempotency_key` unique), `AuditLog`.

## 3. Key Indexes

- `SourceDocument`: `(master_patient_id, created_at DESC)`, `(sha256_hash)`, `(application_id, source_doc_id)` unique.
- `ExtractedObservation`: `(master_patient_id, concept_code, review_status, event_date DESC)`, GIN on `structured_payload`.
- `FieldEvidence`: `(observation_id, page_number)`.
- `AuditLog`: `(correlation_id)`, `(target_type, target_id, created_at DESC)`.
