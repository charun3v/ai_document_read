# Integration Guide — Existing Hospital Django Apps

## Pilot Target: Paediatric MDT

Integration uses the standalone `ai_cdis_client` Django package (`integration_sdk/`), designed for compatibility with **Python 3.10–3.13** and **Django 4.2 LTS / 5.x**.

## Integration Guarantees

1. **Standalone Independence:** Paediatric MDT owns its files, clinical tables, and save transactions.
2. **Designated Areas Only:** Only templates/forms that include `{% aicdis_populate_button %}` or upload hooks interact with AI-CDIS.
3. **Fail-Open Outbox & Circuit Breaker:** If AI-CDIS is offline, uploads still succeed locally and clinical forms remain immediately usable for manual entry.
4. **Kill-Switch:** Setting `AI_CDIS_ENABLED = False` hides AI buttons and stops outbound calls with zero migrations or code edits.

## Mapping Example (Paediatric MDT)

Each host app defines a local mapping class (`mappings/paediatric_mdt/histopathology.py`) translating canonical `concept_code`s to local Django form fields, specifying:
- `allowed_doc_types`
- `field_map` (e.g., `ONCO.PATH.HISTOLOGY` -> `histopathology_type`)
- `critical_fields` (requiring individual clinician tick)
- `protected_fields` (never populated by AI)
- `conflict_policy` (`NEVER_OVERWRITE_SILENTLY` or `APPEND_SERIAL`)
