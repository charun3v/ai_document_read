# Testing & Validation Strategy — AI-CDIS

## 1. Automated Test Tiers (`pytest-django`)

- **Unit Tests (`tests/unit/`):** Canonical schema validation, `PresenceState` rules, deterministic unit conversions, paediatric reference range parsing, patient identity matcher (including `B/o` / `Master` / `Baby` neonatal patterns), bounding-box span alignment.
- **Integration Tests (`tests/integration/`):** REST API contracts, Celery task retries, outbox recovery, circuit breaker, idempotency keys, concurrent review lock checks.
- **Security Tests (`tests/security/`):** Role permission enforcement (front desk/nursing cannot approve), HMAC/JWT tampering rejection, prompt injection payload containment, PHI log redaction.
- **Essential Acceptance Scenarios (Scenarios 1–17):** Full automated test suite verifying every safety scenario prior to pilot release.

## 2. Clinical Validation Benchmark (Phase 2 & 6)

Measured on de-identified retrospective reports across digital PDFs, degraded scans, tables, and narrative reports:
- Document classification & segmentation accuracy
- Field-level Precision, Recall, Numerical Exact-Match, Unit Accuracy, Date Accuracy
- Negation & `NOT_REPORTED` accuracy (zero silent `NOT_REPORTED` -> `ABSENT` flips)
- Hallucination rate & Evidence coordinate accuracy
- Patient mismatch detection sensitivity
- Clinician review time (~30s target for routine blood reports)
