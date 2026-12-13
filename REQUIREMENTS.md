# Requirements Specification — AI-CDIS

## 1. Functional Requirements

- **FR-01 Independent Service:** Standardized authenticated REST API serving multiple Django/PostgreSQL apps without knowledge of their internal table layouts.
- **FR-02 In-App Uploads:** Staff upload PDFs/images inside existing hospital apps (Paediatric MDT, EBRT, etc.) without opening a separate AI portal.
- **FR-03 Separation of Extraction & Approval:** AI outputs are strictly *proposed* values; clinical tables are modified only by the source app after authorized human verification.
- **FR-04 Format Support (MVP):** Digital PDFs, Scanned PDFs, JPEG, PNG. (Phase 5+: TIFF, multipage TIFF, DOCX; later HEIC, HL7/FHIR).
- **FR-05 Preprocessing & Quality Gating:** Integrity/magic-byte check, password-protected PDF detection, page count, embedded text detection, OCR only where needed, deskew/rotation, blank-page detection, quality warning if illegible.
- **FR-06 Multi-Document Segmentation (Phase 5):** Detect logical boundaries inside combined PDFs and allow manual split/merge/reclassify.
- **FR-07 Hierarchical Classification:** Extensible tree covering Laboratory, Imaging, Pathology, Treatment, Clinical, Administrative, and explicit `UNCLASSIFIED` fallback.
- **FR-08 Versioned Clinical Extraction:** Document-specific schemas preserving original text/units alongside normalized values, supporting repeated observations, multiple lesions, and multiple specimens.
- **FR-09 Evidence Traceability:** Every proposed value links to document ID, page number, exact quote, and real document coordinates (`bbox`)—never LLM-invented coordinates.
- **FR-10 Patient Identity Verification:** Multi-identifier check (`UHID`, `Name`, `DOB/Age`, `Sex`, `Accession`) blocking clinical population on `CONFLICTING_IDENTIFIERS` or `CONFIRMED_MISMATCH`.
- **FR-11 Duplicate & Amendment Handling:** SHA-256 + normalized text deduplication; distinguish amended/addendum reports from exact duplicates.
- **FR-12 Populate from Documents & HITL Review:** Draft form population, side-by-side discrepancy display, draft preservation, section approval, critical-field confirmation, concurrent edit lock, idempotent save.
- **FR-13 Cross-App Reuse:** Authorized apps query verified canonical extractions via `UHID` without reprocessing documents.

## 2. Non-Functional & Clinical Safety Requirements

- **NFR-01 Graceful Failure:** If AI-CDIS or inference goes offline, all source apps remain 100% operational for registration, uploads, manual entry, and clinical care.
- **NFR-02 Local Offline Operation:** Runs entirely on hospital LAN with no internet dependency for routine clinical workflows.
- **NFR-03 Explicit Null Semantics:** Distinguish `PRESENT`, `ABSENT`, `NOT_REPORTED`, `NOT_ASSESSED`, `NOT_APPLICABLE`, `UNKNOWN`, `EQUIVOCAL`, `INDETERMINATE`, `UNABLE_TO_EXTRACT`.
- **NFR-04 Frontend Simplicity:** Routine clinical users see only plain labels (`Uploaded`, `Processing`, `Ready for review`, `Needs attention`, `Verified`, `Processing failed`)—never OCR, JSON, prompts, or confidence scores.
- **NFR-05 Performance Target:** Designed for ~100 concurrent hospital users; routine blood report verification targeted at ~30 seconds (validated via usability benchmarking).
