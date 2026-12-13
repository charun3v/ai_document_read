# ADR-0005: Paediatric MDT Pilot & Fail-Open Integration SDK

- **Status:** Accepted (Confirmed by Project Owner)
- **Date:** 2026-12-12

## Context
The **Paediatric MDT** database is the Phase 4 pilot target and must remain 100% standalone if AI-CDIS is unavailable, with AI assistance strictly restricted to designated clinical forms.

## Decision
Deliver `integration_sdk/` (`ai_cdis_client`) compatible with Python 3.10–3.13 and Django 4.2 LTS / 5.x, featuring:
- Opt-in template tags (`{% aicdis_populate_button %}`) on designated forms only.
- Local outbox + short HTTP timeouts (2–3s) + circuit breaker + `AI_CDIS_ENABLED` kill-switch.
- Synthetic `tests/demo_host/` harness for end-to-end validation prior to live Paediatric MDT hookup.

## Consequences
- **Positive:** Zero runtime coupling; manual entry and uploads always succeed; gradual rollout form-by-form.
- **Negative:** Requires a small outbox table/retry hook in the host app when offline sync recovery is desired.
