# ADR-0004: Canonical Clinical Extraction Model & Explicit Presence States

- **Status:** Accepted
- **Date:** 2026-12-12

## Context
Destination applications use differing field names (`primary_site` vs `tumour_site`), oncology reports contain multiple lesions/specimens, and missing clinical items must never be confused with negative findings.

## Decision
Standardize on a canonical `CanonicalObservation` schema with:
1. Normalized concept codes (`concept_code`) + `entity_group` for multi-lesion/multi-specimen nesting.
2. Explicit `PresenceState` (`PRESENT`, `ABSENT`, `NOT_REPORTED`, `NOT_ASSESSED`, etc.).
3. Paediatric-aware context (`patient_age_at_test_days`, `reported_reference_range_low/high`) and provenance (`is_external_institution`, `pathology_review_type`).
4. Deterministic document coordinate alignment (`FieldEvidence.bbox`)—never LLM-generated coordinates.

## Consequences
- **Positive:** Protects against silent negation errors (`NOT_REPORTED` vs `ABSENT`), preserves original units, and enables cross-app reuse.
- **Negative:** Requires per-app mapping configuration (`mappings/<app>/`).
